"""Bounded image decoding and retrieval from the verified Google picture claim."""

import re
from io import BytesIO
from urllib.parse import urlsplit

import anyio
import httpx
from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_EDGE = 4096
SIZE = 512
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
FORMATS = ("JPEG", "PNG", "WEBP")
IMAGE_LIMIT = anyio.CapacityLimiter(2)


class AvatarError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__("Avatar operation failed")
        self.status = status


def normalize(raw: bytes) -> bytes:
    if len(raw) > MAX_BYTES:
        raise AvatarError(413)
    try:
        with Image.open(BytesIO(raw), formats=FORMATS) as image:
            if max(image.size) > MAX_EDGE or getattr(image, "is_animated", False):
                raise AvatarError(422)
            oriented = ImageOps.exif_transpose(image)
            square = ImageOps.fit(oriented.convert("RGBA"), (SIZE, SIZE), Image.Resampling.LANCZOS)
            # A new raster discards EXIF, XMP, ICC and source-container metadata.
            clean = Image.new("RGBA", square.size)
            clean.paste(square)
            output = BytesIO()
            clean.save(output, format="WEBP", quality=82, method=4)
            return output.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise AvatarError(422) from None


async def prepare_image(raw: bytes) -> bytes:
    return await anyio.to_thread.run_sync(normalize, raw, limiter=IMAGE_LIMIT)


def google_image_url(value: str) -> bool:
    if len(value) > 2048 or any(ord(char) <= 32 or ord(char) >= 127 for char in value):
        return False
    try:
        parts = urlsplit(value)
        return (
            parts.scheme == "https"
            and re.fullmatch(r"lh[3-6]\.googleusercontent\.com", parts.netloc) is not None
            and parts.path.startswith("/")
            and not parts.fragment
            and "\\" not in value
        )
    except ValueError:
        return False


async def google_image(url: str) -> bytes:
    if not google_image_url(url):
        raise AvatarError(422)
    try:
        with anyio.fail_after(4):
            async with (
                httpx.AsyncClient(timeout=3, follow_redirects=False, trust_env=False) as client,
                client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as response,
            ):
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                length = response.headers.get("Content-Length", "")
                if content_type not in IMAGE_TYPES or (
                    length and (not length.isdecimal() or int(length) > MAX_BYTES)
                ):
                    raise AvatarError(422)
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise AvatarError(422)
                data = bytearray()
                async for chunk in response.aiter_raw():
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise AvatarError(413)
                    data.extend(chunk)
        return await prepare_image(bytes(data))
    except (httpx.HTTPError, TimeoutError, ValueError):
        raise AvatarError(503) from None
