import os
import re
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO, BinaryIO, Protocol

from app.core.config import Settings

WORKSPACE = Path(__file__).resolve().parents[3]
S3_PREFIX = "s3/"
S3_DOCUMENT_PREFIX = "s3/doc/"
KEY = re.compile(r"[0-9a-f]{64}\.pdf")
PDF_MIME = "application/pdf"


class DocumentError(ValueError):
    def __init__(self, code: str, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass(frozen=True)
class StoredPDF:
    key: str
    checksum: str
    size: int


class DocumentStorage(Protocol):
    def store(self, stream: BinaryIO, limit: int) -> StoredPDF: ...
    def materialize(self, key: str, directory: Path, limit: int) -> Path: ...


def local_file(path: Path) -> Path:
    local = path.resolve()
    if not local.is_relative_to(WORKSPACE) or not local.is_file():
        raise DocumentError("invalid_local_path")
    return local


class LocalDocumentStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def path(self, key: str) -> Path:
        if not KEY.fullmatch(key):
            raise DocumentError("invalid_storage_key")
        file = self.root / key
        if file.is_symlink():
            raise DocumentError("invalid_storage_key")
        return file

    def materialize(self, key: str, directory: Path, limit: int) -> Path:
        file = self.path(key)
        if not file.is_file():
            raise DocumentError("storage_unavailable", retryable=True)
        if file.stat().st_size > limit:
            raise DocumentError("size_limit")
        return file

    def store(self, stream: BinaryIO, limit: int) -> StoredPDF:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=self.root, prefix=".incoming-") as staged:
            stored = stage_pdf(stream, staged.file, limit)
            staged.flush()
            os.fsync(staged.fileno())
            target = self.path(stored.key)
            try:
                os.link(staged.name, target)
            except FileExistsError:
                if not target.is_file() or target.stat().st_size != stored.size:
                    raise DocumentError("storage_conflict") from None
        return stored


def stage_pdf(stream: BinaryIO, staged: IO[bytes], limit: int) -> StoredPDF:
    digest = sha256()
    size = 0
    suffix = b""
    while chunk := stream.read(64 * 1024):
        if size == 0 and not chunk.startswith(b"%PDF-"):
            raise DocumentError("invalid_pdf")
        size += len(chunk)
        if size > limit:
            raise DocumentError("size_limit")
        digest.update(chunk)
        staged.write(chunk)
        suffix = (suffix + chunk)[-1024:]
    if not size or not suffix.rstrip().endswith(b"%%EOF"):
        raise DocumentError("invalid_pdf")
    checksum = digest.hexdigest()
    return StoredPDF(checksum + ".pdf", checksum, size)


def document_storage(settings: Settings, *, key: str | None = None) -> DocumentStorage:
    if key.startswith(S3_PREFIX) if key is not None else settings.storage_backend == "s3":
        from app.services.s3_storage import S3DocumentStorage

        return S3DocumentStorage(settings, key=key)
    root = (settings.document_storage_path or WORKSPACE / "local-data" / "documents").resolve()
    if not root.is_relative_to(WORKSPACE / "local-data"):
        raise DocumentError("invalid_storage_directory")
    return LocalDocumentStorage(root)
