from datetime import UTC, datetime, timedelta
from io import BytesIO
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from botocore.exceptions import ClientError
from PIL import Image
from pydantic import SecretStr
from sqlalchemy import select, update
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, credentials, register_and_login, settings

from app.accounts import avatar_images, avatars
from app.accounts.avatar_images import MAX_BYTES, AvatarError, google_image_url, normalize
from app.accounts.google import GoogleIdentity
from app.api.v1.endpoints import google
from app.db.models.account import AvatarCleanup
from app.main import create_app
from app.services import s3_storage

AVATAR = API + "/account/avatar"
OAUTH = API + "/auth/google"
PHOTO = "https://lh3.googleusercontent.com/fixture"


def sample(format="PNG", size=(120, 84), color="blue"):
    output = BytesIO()
    image = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[270] = "Synthetic metadata"
    image.save(output, format=format, exif=exif)
    return output.getvalue()


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
def test_image_formats_are_normalized_and_metadata_is_removed(format):
    with Image.open(BytesIO(normalize(sample(format)))) as result:
        assert (result.format, result.size) == ("WEBP", (512, 512))
        assert not result.getexif()
        assert not {"exif", "xmp", "icc_profile"} & result.info.keys()


@pytest.mark.parametrize(
    ("factory", "status"),
    [
        (lambda: b"<svg />", 422),
        (lambda: b"\xff\xd8\xffbroken", 422),
        (lambda: sample(size=(4097, 10)), 422),
        (lambda: b"x" * (MAX_BYTES + 1), 413),
    ],
)
def test_invalid_images_are_rejected(factory, status):
    with pytest.raises(AvatarError) as error:
        normalize(factory())
    assert error.value.status == status


@pytest.mark.parametrize(
    "url",
    [
        "http://lh3.googleusercontent.com/image",
        "https://lh3.googleusercontent.com:443/image",
        "https://lh3.googleusercontent.com.example.test/image",
        "https://lh3.googleusercontent.com@somewhere.test/image",
        "https://127.0.0.1/image",
        "https://lh3.googleusercontent.com\\@somewhere.test/image",
    ],
)
def test_only_exact_google_image_hosts_are_permitted(url):
    assert google_image_url(PHOTO)
    assert not google_image_url(url)


class ImageStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield sample()


async def test_google_download_validates_stream_and_refuses_redirects(monkeypatch):
    client = httpx.AsyncClient
    requested = []
    redirect = False

    def handler(request):
        requested.append(str(request.url))
        if redirect:
            return httpx.Response(302, headers={"Location": "https://example.test/redirect"})
        return httpx.Response(200, headers={"Content-Type": "image/png"}, stream=ImageStream())

    def fake_client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(avatar_images.httpx, "AsyncClient", fake_client)
    assert (await avatar_images.google_image(PHOTO)).startswith(b"RIFF")
    redirect = True
    with pytest.raises(AvatarError):
        await avatar_images.google_image(PHOTO)
    assert requested == [PHOTO, PHOTO]


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.removed = []
        self.fail_put = False
        self.fail_read = False
        self.fail_remove = False

    def put_object(self, **params):
        if self.fail_put:
            raise ClientError({"Error": {"Code": "Unavailable"}}, "PutObject")
        assert params["Bucket"] == "avatar-fixture"
        assert params["ContentType"] == "image/webp"
        assert params["CacheControl"] == "private, no-store"
        assert "ACL" not in params and params["IfNoneMatch"] == "*"
        self.objects[params["Key"]] = params["Body"]

    def generate_presigned_url(self, operation, *, Params, ExpiresIn):
        assert operation == "get_object" and ExpiresIn == 90
        assert Params["Key"] in self.objects
        return "https://s3.example.test/" + Params["Key"]

    def get_object(self, **params):
        if self.fail_read:
            raise ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
        if params["Key"] not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        value = self.objects[params["Key"]]
        return {"Body": BytesIO(value), "ContentType": "image/webp", "ContentLength": len(value)}

    def delete_object(self, **params):
        if self.fail_remove:
            raise ClientError({"Error": {"Code": "Unavailable"}}, "DeleteObject")
        self.removed.append(params["Key"])
        self.objects.pop(params["Key"], None)


@pytest.fixture
def fake_storage(monkeypatch):
    storage = FakeS3()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *args, **kwargs: storage)
    return storage


def avatar_settings(isolated):
    return settings(
        isolated,
        aws_s3_bucket="avatar-fixture",
        aws_region="us-east-2",
        s3_presigned_url_expiry=90,
        google_client_id="avatar-fixture.apps.googleusercontent.com",
        google_client_secret=SecretStr("synthetic"),
    )


@pytest.mark.integration
async def test_private_upload_replacement_failure_removal_and_cleanup(
    isolated_settings, fake_storage
):
    cfg = avatar_settings(isolated_settings)
    app = create_app(cfg)
    transport = httpx.ASGITransport(app=app)
    email = f"{uuid4().hex}@example.test"
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN}) as user,
        httpx.AsyncClient(
            transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN}
        ) as other,
    ):
        assert (await user.get(AVATAR)).status_code == 401
        assert (await user.get(AVATAR + "/image")).status_code == 401
        await register_and_login(user, email)
        owner = (await user.get(AVATAR)).json()["user_id"]
        await register_and_login(other, f"{uuid4().hex}@example.test")

        async def put(client=user, data=None, origin=ORIGIN):
            return await client.put(
                AVATAR,
                content=sample() if data is None else data,
                headers={"Content-Type": "image/png", "Origin": origin},
            )

        assert (await put(origin="https://untrusted.example.test")).status_code == 403
        assert (await put(other, b"not a PNG")).status_code == 422
        assert (await put(other, b"x" * (MAX_BYTES + 1))).status_code == 413
        first = await put()
        assert first.status_code == 200 and first.headers["Cache-Control"] == "private, no-store"
        first_url = first.json()["url"]
        assert first.json()["source"] == "custom" and f"/avatars/{owner}/" in first_url
        assert (await other.get(AVATAR)).json()["url"] is None
        assert (
            await other.get(AVATAR + "/image", params={"version": first.json()["image_version"]})
        ).status_code == 404
        image = await user.get(AVATAR + "/image")
        assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
        assert image.headers["cache-control"] == "private, no-store"
        assert image.content == next(iter(fake_storage.objects.values()))
        fake_storage.fail_read = True
        assert (await user.get(AVATAR + "/image")).status_code == 503
        fake_storage.fail_read = False
        assert (await other.delete(AVATAR)).json()["url"] is None
        assert (await user.get(AVATAR)).json()["url"] == first_url

        fake_storage.fail_put = True
        assert (await put()).status_code == 503
        assert (await user.get(AVATAR)).json()["url"] == first_url
        fake_storage.fail_put = False
        second = await put(data=sample(color="green"))
        assert second.json()["url"] != first_url
        assert second.json()["image_version"] != first.json()["image_version"]
        assert len(fake_storage.objects) == 1 and len(fake_storage.removed) == 1
        assert (await user.get(AVATAR + "/image")).content == next(
            iter(fake_storage.objects.values())
        )
        fake_storage.fail_remove = True
        third = await put(data=sample(color="purple"))
        assert (
            third.status_code == 200
            and third.json()["image_version"] != second.json()["image_version"]
        )
        assert len(fake_storage.objects) == 2 and len(fake_storage.removed) == 1
        assert (await user.post(API + "/auth/logout")).status_code == 200
        assert (await user.post(API + "/auth/login", json=credentials(email))).status_code == 200
        assert (await user.get(AVATAR)).json()["url"] == third.json()["url"]
        assert (await user.delete(AVATAR)).json()["source"] is None
        fake_storage.fail_remove = True
        await avatars.clean_avatars(cfg, app.state.sessions)
        assert len(fake_storage.objects) == 2
        fake_storage.fail_remove = False
        async with app.state.sessions.begin() as db:
            await db.execute(
                update(AvatarCleanup).values(not_before=datetime.now(UTC) - timedelta(seconds=1))
            )
        await avatars.clean_avatars(cfg, app.state.sessions)
        assert not fake_storage.objects
        async with app.state.sessions() as db:
            assert not (await db.scalars(select(AvatarCleanup))).all()
        assert (await user.get(AVATAR + "/image")).status_code == 404
        assert (await put()).status_code == 429


@pytest.mark.integration
async def test_google_import_once_restore_and_oauth_survives_unavailable_images(
    isolated_settings, fake_storage, monkeypatch
):
    cfg = avatar_settings(isolated_settings)
    app = create_app(cfg)
    identity = GoogleIdentity(
        sub=uuid4().hex, email=f"{uuid4().hex}@example.test", email_verified=True, picture=PHOTO
    )
    downloads = []
    fail_download = False

    async def exchange(*args):
        return identity

    async def image(url):
        downloads.append(url)
        if fail_download:
            raise AvatarError(503)
        return normalize(sample())

    monkeypatch.setattr(google, "exchange", exchange)
    monkeypatch.setattr(avatars, "google_image", image)
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN}
        ) as browser,
    ):

        async def callback(url):
            state = parse_qs(urlsplit(url).query)["state"][0]
            cookie = f"tp_google_state={state}"
            if access := browser.cookies.get("tp_access"):
                cookie += f"; tp_access={access}"
            return await browser.get(
                OAUTH + "/callback",
                params={"state": state, "code": "synthetic"},
                headers={"Cookie": cookie},
            )

        async def sign_in():
            browser.cookies.clear()
            start = await browser.get(OAUTH + "/start")
            response = await callback(start.headers["location"])
            assert response.headers["location"] == "/account"
            assert (await browser.get(API + "/auth/me")).status_code == 200
            return (await browser.get(AVATAR)).json()

        subject = identity.sub
        first = await sign_in()
        assert first["source"] == "google" and first["url"]
        assert (await sign_in())["url"] == first["url"] and downloads == [PHOTO]
        custom = (
            await browser.put(AVATAR, content=sample(), headers={"Content-Type": "image/png"})
        ).json()
        assert custom["source"] == "custom"
        assert (await sign_in())["url"] == custom["url"] and downloads == [PHOTO]

        restore = await browser.post(AVATAR + "/restore-google")
        identity.sub = uuid4().hex
        assert (
            (await callback(restore.json()["authorization_url"]))
            .headers["location"]
            .endswith("avatar=authorization-failed")
        )
        assert (await browser.get(AVATAR)).json()["source"] == "custom"

        identity.sub = subject
        restore = await browser.post(AVATAR + "/restore-google")
        assert (
            (await callback(restore.json()["authorization_url"]))
            .headers["location"]
            .endswith("avatar=restored")
        )
        assert (await browser.get(AVATAR)).json()["source"] == "google"
        assert downloads == [PHOTO, PHOTO]
        for expected, picture, download_failure, storage_failure in (
            ("no-photo", None, False, False),
            ("download-failed", PHOTO, True, False),
        ):
            identity.picture, fail_download = picture, download_failure
            fake_storage.fail_put = storage_failure
            attempt = await browser.post(AVATAR + "/restore-google")
            result = await callback(attempt.json()["authorization_url"])
            assert result.headers["location"].endswith("avatar=" + expected)
            assert (await browser.get(AVATAR)).json()["source"] == "google"

        for picture, storage_failure in ((None, False), (PHOTO, False), (PHOTO, True)):
            identity.sub, identity.email, identity.picture = (
                uuid4().hex,
                f"{uuid4().hex}@example.test",
                picture,
            )
            fail_download = not storage_failure
            fake_storage.fail_put = storage_failure
            assert (await sign_in())["source"] is None


@pytest.mark.parametrize(
    ("profile", "status", "expected"),
    [
        ({"sub": "fixture", "picture": PHOTO}, 200, PHOTO),
        ({"sub": "fixture"}, 200, None),
        ({"sub": "different", "picture": PHOTO}, 200, 422),
        ({}, 503, 503),
    ],
)
async def test_google_userinfo_fallback_verifies_subject_and_keeps_token_private(
    monkeypatch, profile, status, expected
):
    from app.accounts import google as oidc

    identity = GoogleIdentity(
        sub="fixture",
        email="fixture@example.test",
        email_verified=True,
        profile_token=SecretStr("fixture-token"),
    )
    client = httpx.AsyncClient

    def handler(request):
        assert request.url == oidc.USERINFO
        assert request.headers["Authorization"] == "Bearer fixture-token"
        return httpx.Response(status, json=profile)

    monkeypatch.setattr(
        oidc.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    assert "profile_token" not in identity.model_dump()
    assert "fixture-token" not in repr(identity)
    if isinstance(expected, int):
        with pytest.raises(AvatarError) as error:
            await oidc.picture_url(identity)
        assert error.value.status == expected
    else:
        assert await oidc.picture_url(identity) == expected


async def test_google_userinfo_is_skipped_for_a_trusted_token_picture():
    from app.accounts.google import picture_url

    identity = GoogleIdentity(
        sub="fixture", email="fixture@example.test", email_verified=True, picture=PHOTO
    )
    assert await picture_url(identity) == PHOTO
