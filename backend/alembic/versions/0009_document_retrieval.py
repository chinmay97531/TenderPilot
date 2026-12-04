"""Add version-scoped document retrieval indexes and jobs."""

from alembic import op

revision = "0009_document_retrieval"
down_revision = "0008_accounts_eligibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE document_chunks (
        id UUID NOT NULL,
        version_id UUID NOT NULL,
        ordinal INTEGER NOT NULL,
        section VARCHAR(160) NOT NULL,
        page_start INTEGER NOT NULL,
        page_end INTEGER NOT NULL,
        kind VARCHAR(8) NOT NULL,
        content TEXT NOT NULL,
        normalized TEXT NOT NULL,
        digest VARCHAR(64) NOT NULL,
        tokens INTEGER NOT NULL,
        search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', section || ' ' ||
            normalized)) STORED NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_document_chunks PRIMARY KEY (id),
        CONSTRAINT uq_document_chunks_version_id_ordinal UNIQUE (version_id, ordinal),
        CONSTRAINT ck_document_chunks_valid_range CHECK (page_start > 0 AND page_end >= page_start
            AND tokens > 0),
        CONSTRAINT fk_document_chunks_version_id_document_versions FOREIGN KEY(version_id)
            REFERENCES document_versions (id) ON DELETE CASCADE
    )
    """)
    op.execute(
        "CREATE INDEX ix_document_chunks_search ON document_chunks USING gin (search_vector)"
    )
    op.execute(
        "CREATE INDEX ix_document_chunks_version_digest ON document_chunks (version_id, digest)"
    )
    op.execute("""
    CREATE TABLE chunk_embeddings (
        chunk_id UUID NOT NULL,
        profile VARCHAR(64) NOT NULL,
        model VARCHAR(150) NOT NULL,
        dimensions INTEGER NOT NULL,
        embedding VECTOR NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_chunk_embeddings PRIMARY KEY (chunk_id, profile),
        CONSTRAINT ck_chunk_embeddings_matching_dimensions CHECK (dimensions BETWEEN 1 AND 3072
            AND vector_dims(embedding) = dimensions),
        CONSTRAINT fk_chunk_embeddings_chunk_id_document_chunks FOREIGN KEY(chunk_id) REFERENCES
            document_chunks (id) ON DELETE CASCADE
    )
    """)
    op.execute("""
    CREATE TABLE document_index_jobs (
        version_id UUID NOT NULL,
        profile VARCHAR(64) NOT NULL,
        layout VARCHAR(64) NOT NULL,
        status VARCHAR(12) DEFAULT 'queued' NOT NULL,
        chunk_count INTEGER DEFAULT '0' NOT NULL,
        embedded_count INTEGER DEFAULT '0' NOT NULL,
        chunks_built BOOLEAN DEFAULT 'false' NOT NULL,
        attempts INTEGER DEFAULT '0' NOT NULL,
        available_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        lease_until TIMESTAMP WITH TIME ZONE,
        claim UUID,
        error_code VARCHAR(40),
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_document_index_jobs PRIMARY KEY (id),
        CONSTRAINT ck_document_index_jobs_valid_status CHECK (status IN
            ('queued','chunking','embedding','ready','failed')),
        CONSTRAINT ck_document_index_jobs_valid_progress CHECK (chunk_count >= embedded_count AND
            embedded_count >= 0),
        CONSTRAINT uq_document_index_jobs_version_id UNIQUE (version_id),
        CONSTRAINT fk_document_index_jobs_version_id_document_versions FOREIGN KEY(version_id)
            REFERENCES document_versions (id) ON DELETE CASCADE
    )
    """)
    op.execute(
        "CREATE INDEX ix_document_index_jobs_lease ON document_index_jobs "
        "(profile, status, lease_until)"
    )
    op.execute(
        "CREATE INDEX ix_document_index_jobs_queue ON document_index_jobs "
        "(profile, status, available_at)"
    )


def downgrade() -> None:
    op.drop_table("document_index_jobs")
    op.drop_table("chunk_embeddings")
    op.drop_table("document_chunks")
