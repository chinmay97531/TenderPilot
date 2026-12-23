"""Private S3 storage for immutable, content-addressed PDF versions."""

from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryFile
from typing import Any, BinaryIO

import boto3  # type: ignore[import-untyped]
from botocore.config import Config  # type: ignore[import-untyped]
from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]

from app.core.config import Settings
from app.services.document_storage import (
    KEY,
    PDF_MIME,
    S3_DOCUMENT_PREFIX,
    S3_PREFIX,
    DocumentError,
    StoredPDF,
    stage_pdf,
)


class S3Storage:
    def __init__(
        self, settings: Settings, *, bucket: str | None = None, client: Any = None
    ) -> None:
        bucket = bucket or settings.aws_s3_bucket
        if not bucket or not settings.aws_region:
            raise DocumentError("storage_configuration_unavailable")
        self.bucket = bucket
        self.expiry = settings.s3_presigned_url_expiry
        credentials = {}
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            credentials = {
                "aws_access_key_id": settings.aws_access_key_id.get_secret_value(),
                "aws_secret_access_key": settings.aws_secret_access_key.get_secret_value(),
            }
            if settings.aws_session_token:
                credentials["aws_session_token"] = settings.aws_session_token.get_secret_value()
        try:
            self.client = (
                client
                if client is not None
                else boto3.client(
                    "s3",
                    region_name=settings.aws_region,
                    config=Config(
                        signature_version="s3v4",
                        connect_timeout=3,
                        read_timeout=8,
                        retries={"mode": "standard", "total_max_attempts": 2},
                    ),
                    **credentials,
                )
            )
        except BotoCoreError:
            raise DocumentError("storage_unavailable", retryable=True) from None


class S3DocumentStorage(S3Storage):
    def __init__(self, settings: Settings, *, key: str | None = None, client: Any = None) -> None:
        use_document_bucket = (
            key.startswith(S3_DOCUMENT_PREFIX)
            if key is not None
            else bool(settings.s3_document_bucket_name)
        )
        if use_document_bucket and not settings.s3_document_bucket_name:
            raise DocumentError("storage_configuration_unavailable")
        self.temp_root = settings.serverless_temp_root
        self.storage_prefix = S3_DOCUMENT_PREFIX if use_document_bucket else S3_PREFIX
        super().__init__(
            settings,
            bucket=settings.s3_document_bucket_name if use_document_bucket else None,
            client=client,
        )

    def object_key(self, key: str) -> str:
        filename = key.removeprefix(self.storage_prefix)
        if filename == key or not KEY.fullmatch(filename):
            raise DocumentError("invalid_storage_key")
        return "pdf/v1/" + filename

    def store(self, stream: BinaryIO, limit: int) -> StoredPDF:
        root = self.temp_root
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with TemporaryFile(dir=root) as staged:
            pdf = stage_pdf(stream, staged, limit)
            stored = StoredPDF(self.storage_prefix + pdf.key, pdf.checksum, pdf.size)
            key = self.object_key(stored.key)
            checksum = b64encode(bytes.fromhex(stored.checksum)).decode()
            try:
                for attempt in range(2):
                    staged.seek(0)
                    try:
                        self.client.put_object(
                            Bucket=self.bucket,
                            Key=key,
                            Body=staged,
                            ContentType=PDF_MIME,
                            ContentLength=stored.size,
                            ChecksumSHA256=checksum,
                            IfNoneMatch="*",
                        )
                    except ClientError as error:
                        status = error.response["ResponseMetadata"]["HTTPStatusCode"]
                        if status == 409 and not attempt:
                            continue
                        if status != 412:
                            raise
                        existing = self.client.head_object(
                            Bucket=self.bucket, Key=key, ChecksumMode="ENABLED"
                        )
                        if (
                            existing.get("ChecksumSHA256") != checksum
                            or existing.get("ContentLength") != stored.size
                            or existing.get("ContentType") != PDF_MIME
                        ):
                            raise DocumentError("storage_conflict") from None
                    return stored
            except (BotoCoreError, ClientError):
                raise DocumentError("storage_upload_failed", retryable=True) from None
        raise AssertionError("Upload retry loop ended unexpectedly")

    def materialize(self, key: str, directory: Path, limit: int) -> Path:
        object_key = self.object_key(key)
        target = directory / "source.pdf"
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=object_key)
            body = response["Body"]
            try:
                if response.get("ContentType") != PDF_MIME:
                    raise DocumentError("invalid_document_response")
                if response["ContentLength"] > limit:
                    raise DocumentError("size_limit")
                with target.open("xb") as staged:
                    stored = stage_pdf(body, staged, limit)
                if (
                    stored.key != key.removeprefix(self.storage_prefix)
                    or stored.size != response["ContentLength"]
                ):
                    raise DocumentError("storage_checksum_mismatch")
            finally:
                body.close()
        except (BotoCoreError, ClientError):
            raise DocumentError("storage_unavailable", retryable=True) from None
        return target

    def download_url(self, key: str, *, inline: bool = False) -> str:
        disposition = "inline" if inline else "attachment"
        try:
            url: str = self.client.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": self.bucket,
                    "Key": self.object_key(key),
                    "ResponseContentDisposition": f'{disposition}; filename="tender-document.pdf"',
                    "ResponseContentType": PDF_MIME,
                    "ResponseCacheControl": "private, no-store",
                },
                ExpiresIn=self.expiry,
            )
        except (BotoCoreError, ClientError):
            raise DocumentError("storage_unavailable", retryable=True) from None
        return url
