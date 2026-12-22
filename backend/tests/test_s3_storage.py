import io
from base64 import b64encode
from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import boto3
import httpx
import pytest
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber
from pdf_fixture import pdf, text_page
from phase8_fixtures import synthetic
from sqlalchemy import select
from test_integration import isolated_settings as isolated_settings
from test_phase8_accounts import API, ORIGIN, register_and_login, settings

from app.core.config import Settings
from app.db.models.tender import TenderDocument
from app.main import create_app
from app.services.document_acquisition import persist_version
from app.services.document_jobs import process_one
from app.services.document_storage import DocumentError, document_storage
from app.services.s3_storage import S3DocumentStorage


def client():
    return boto3.client(
        "s3",
        region_name="us-east-2",
        aws_access_key_id="synthetic-id",
        aws_secret_access_key="synthetic-secret",
    )


def metadata(data):
    checksum = sha256(data).digest()
    return (
        "pdf/v1/" + checksum.hex() + ".pdf",
        b64encode(checksum).decode(),
    )


def get_response(stub, data, key):
    stub.add_response(
        "get_object",
        {
            "Body": StreamingBody(io.BytesIO(data), len(data)),
            "ContentType": "application/pdf",
            "ContentLength": len(data),
        },
        {"Bucket": "fixture-documents", "Key": key},
    )


def expect_put(stub, data, key, checksum):
    stub.add_response(
        "put_object",
        {"ChecksumSHA256": checksum},
        {
            "Bucket": "fixture-documents",
            "Key": key,
            "Body": ANY,
            "ContentType": "application/pdf",
            "ContentLength": len(data),
            "ChecksumSHA256": checksum,
            "IfNoneMatch": "*",
        },
    )


def test_s3_immutable_replay_checks_checksum_and_bounds(tmp_path):
    cfg = Settings(_env_file=None, s3_bucket_name="fixture-documents", aws_region="us-east-2")
    sdk = client()
    data = pdf(text_page("Synthetic notice"))
    key, checksum = metadata(data)
    with Stubber(sdk) as stub:
        expect_put(stub, data, key, checksum)
        stub.add_client_error("put_object", "PreconditionFailed", http_status_code=412)
        stub.add_response(
            "head_object",
            {
                "ContentType": "application/pdf",
                "ChecksumSHA256": checksum,
                "ContentLength": len(data),
            },
            {"Bucket": "fixture-documents", "Key": key, "ChecksumMode": "ENABLED"},
        )
        get_response(stub, data, key)
        store = S3DocumentStorage(cfg, client=sdk)
        first = store.store(io.BytesIO(data), 100_000)
        assert store.store(io.BytesIO(data), 100_000) == first
        assert store.materialize(first.key, tmp_path, 100_000).read_bytes() == data
        assert first.key == "s3/" + sha256(data).hexdigest() + ".pdf"
        with pytest.raises(DocumentError, match="invalid_pdf"):
            store.store(io.BytesIO(b"<html>"), 100_000)
        with pytest.raises(DocumentError, match="size_limit"):
            store.store(io.BytesIO(data), 4)
        stub.assert_no_pending_responses()


def test_documents_override_keeps_legacy_reads_and_avatars_in_default_bucket(tmp_path, monkeypatch):
    from app.accounts.avatars import S3AvatarStorage
    from app.services import s3_storage

    cfg = Settings(
        _env_file=None,
        storage_backend="s3",
        s3_bucket_name="fixture-default",
        s3_document_bucket_name="fixture-documents",
        aws_region="us-east-2",
    )
    sdk = client()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *_args, **_kwargs: sdk)
    data = pdf(text_page("Synthetic corrigendum"))
    object_key, checksum = metadata(data)
    filename = object_key.removeprefix("pdf/v1/")
    legacy = "s3/" + filename
    with Stubber(sdk) as stub:
        expect_put(stub, data, object_key, checksum)
        get_response(stub, data, object_key)
        stub.add_response(
            "get_object",
            {
                "Body": StreamingBody(io.BytesIO(data), len(data)),
                "ContentType": "application/pdf",
                "ContentLength": len(data),
            },
            {"Bucket": "fixture-default", "Key": object_key},
        )
        stored = document_storage(cfg).store(io.BytesIO(data), 100_000)
        assert stored.key == "s3/doc/" + filename
        current_dir = tmp_path / "current"
        current_dir.mkdir()
        assert (
            document_storage(cfg, key=stored.key)
            .materialize(stored.key, current_dir, 100_000)
            .read_bytes()
            == data
        )
        assert (
            document_storage(cfg, key=legacy).materialize(legacy, tmp_path, 100_000).read_bytes()
            == data
        )
        stub.assert_no_pending_responses()
    assert S3AvatarStorage(cfg, client=sdk).bucket == "fixture-default"
    assert "fixture-default" in S3DocumentStorage(cfg, key=legacy, client=sdk).download_url(legacy)
    assert "fixture-documents" in S3DocumentStorage(cfg, key=stored.key, client=sdk).download_url(
        stored.key
    )


@pytest.mark.integration
async def test_s3_worker_and_published_signed_link(isolated_settings, monkeypatch):
    from app.services import s3_storage

    sdk = client()
    monkeypatch.setattr(s3_storage.boto3, "client", lambda *_args, **_kwargs: sdk)
    data = pdf(text_page("Published synthetic S3 notice"), text_page("Second page deposit clause"))
    key, checksum = metadata(data)
    cfg = settings(
        isolated_settings,
        storage_backend="s3",
        aws_s3_bucket="fixture-default",
        s3_document_bucket_name="fixture-documents",
        aws_region="us-east-2",
        fetch_data=False,
    )
    app = create_app(cfg)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=ORIGIN, headers={"Origin": ORIGIN}
        ) as owner,
    ):
        with Stubber(sdk) as stub:
            expect_put(stub, data, key, checksum)
            get_response(stub, data, key)
            stored = S3DocumentStorage(cfg).store(io.BytesIO(data), 100_000)
            async with app.state.sessions.begin() as session:
                tender = await synthetic(session)
                document = await session.scalar(
                    select(TenderDocument).where(TenderDocument.tender_id == tender)
                )
                document.assistant_searchable = True
                version = await persist_version(session, document, stored, "notice.pdf", cfg)
                version.available_at = datetime(2000, 1, 1, tzinfo=UTC)
                assert (
                    await persist_version(session, document, stored, "notice.pdf", cfg)
                ).id == version.id
                path = API + f"/assistant/sources/{tender}/{document.id}/{version.id}"
            assert await process_one(app.state.sessions, cfg)
            stub.assert_no_pending_responses()

        assert (await owner.get(path + "/download")).status_code == 401
        await register_and_login(owner, f"{uuid4().hex}@example.test")
        preview = await owner.get(path)
        assert preview.json()["download_available"]
        assert "Published synthetic S3 notice" in preview.json()["items"][0]["normalized_text"]
        assert preview.json()["total"] == 2
        matches = await owner.get(path, params={"q": "DEPOSIT"})
        assert matches.json()["total"] == 1 and matches.json()["items"][0]["page_number"] == 2
        assert (await owner.get(path, params={"q": "%"})).json()["total"] == 0
        assert (await owner.get(path, params={"q": "x" * 121})).status_code == 422
        signed = await owner.get(path + "/download")
        assert signed.status_code == 200
        assert signed.headers["Cache-Control"] == "private, no-store"
        query = parse_qs(urlsplit(signed.json()["url"]).query)
        assert query["response-content-disposition"][0].startswith("attachment;")
        inline = await owner.get(path + "/download?inline=true")
        options = parse_qs(urlsplit(inline.json()["url"]).query)
        assert options["response-content-disposition"][0].startswith("inline;")
        assert options["response-cache-control"] == ["private, no-store"]
        assert query["X-Amz-Expires"] == [str(cfg.s3_presigned_url_expiry)]
        async with app.state.sessions.begin() as session:
            (await session.get(TenderDocument, document.id)).assistant_searchable = False
        assert (await owner.get(path + "/download")).status_code == 404
        assert (await owner.get(path + "/download?inline=true")).status_code == 404
        assert (await owner.get(path + "?q=deposit")).status_code == 404
