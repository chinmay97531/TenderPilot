# Tender document storage

The existing `tender_documents` row identifies a logical document and owns its
versions. The owning tender determines the procurement source. A source-linked
document has an existing verified reference. A generated URL held in the
unverified state is only a discovery record. A locally imported PDF uses a
logical identity derived from its tender, document kind, and operator title.
The operator must select the correct tender UUID and confirm provenance before
import. The application verifies that the selected tender exists.

A version stores the original filename as metadata, `application/pdf`, byte
size, SHA-256, storage key, acquisition timestamp, extracted metadata, and
worker state. Imports of identical bytes to the same document return the
existing version. Changed bytes under the same title and kind get a new version.
Identical bytes can be shared physically across tenders. Access checks always
start from tender, logical document and version IDs.

The filesystem adapter stores objects under the ignored `local-data/documents/`
directory by a generated checksum key. It validates bounds and PDF markers,
writes a temporary file, flushes it, and atomically links it into place. An
interrupted import cannot create an acquired version in PostgreSQL. A failed
database transaction can leave an unreferenced checksum object. Retention and
garbage collection are manual and no originals are automatically removed.
S3 uses immutable `pdf/v1/<sha256>.pdf` object keys, verifies SHA-256 and
length on replay, and stages bounded, verified reads for extraction. Public
access stays blocked at the bucket, and authenticated downloads of published
versions use short-lived presigned URLs. Existing local keys remain readable.

Remote acquisition requires `FETCH_DATA=true`, explicit approval, and an existing verified
reference associated with the supplied tender. This adapter accepts only an
HTTPS GeM main-document path on the exact issuer host. It rejects redirects,
non-PDF MIME types, excess size and incomplete files. The existing GeM
Retry-After rules apply. Local imports support BOQ, technical, corrigendum,
supporting attachments and conditions as additional document kinds. GeM flags
do not provide verifiable attachment URLs.

Keep the object directory outside public assets and deploy the API and worker
with the same private storage location. Mount a persistent private directory at
`/local-data` when using containers for the document pipeline. With the host
virtual environment the default is the repository’s ignored `local-data/`.

See the [production deployment guide](production-deployment.md) for AWS
credentials, IAM scope, and backend process configuration.


Set `S3_DOCUMENT_BUCKET_NAME` to store new tender PDFs and corrigenda in a
separate private bucket in `AWS_REGION`. New records use `s3/doc/` references
and the same `pdf/v1/` object structure. Older `s3/` references still resolve
against `S3_BUCKET_NAME`. Local references still resolve from disk. Keep both
bucket mappings available while records reference them.
