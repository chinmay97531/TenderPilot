"""Add private assistant conversations, requests, and evidence citations."""

from alembic import op

revision = "0010_tender_assistant"
down_revision = "0009_document_retrieval"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE assistant_conversations (
        user_id UUID NOT NULL,
        tender_id UUID NOT NULL,
        title VARCHAR(100) NOT NULL,
        updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_assistant_conversations PRIMARY KEY (id),
        CONSTRAINT fk_assistant_conversations_user_id_users FOREIGN KEY(user_id) REFERENCES users
            (id) ON DELETE CASCADE,
        CONSTRAINT fk_assistant_conversations_tender_id_tenders FOREIGN KEY(tender_id) REFERENCES
            tenders (id) ON DELETE CASCADE
    )
    """)
    op.execute(
        "CREATE INDEX ix_assistant_conversations_owner_tender ON assistant_conversations "
        "(user_id, tender_id, updated_at)"
    )
    op.execute("""
    CREATE TABLE assistant_messages (
        conversation_id UUID NOT NULL,
        question TEXT NOT NULL,
        status VARCHAR(12) NOT NULL,
        model VARCHAR(150) NOT NULL,
        prompt_version VARCHAR(30) NOT NULL,
        deadline_at TIMESTAMP WITH TIME ZONE NOT NULL,
        result JSONB,
        usage JSONB,
        error_code VARCHAR(40),
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_assistant_messages PRIMARY KEY (id),
        CONSTRAINT ck_assistant_messages_valid_status CHECK (status IN
            ('running','completed','failed','cancelled')),
        CONSTRAINT fk_assistant_messages_conversation_id_assistant_conversations FOREIGN
            KEY(conversation_id) REFERENCES assistant_conversations (id) ON DELETE CASCADE
    )
    """)
    op.execute(
        "CREATE INDEX ix_assistant_messages_history ON assistant_messages "
        "(conversation_id, created_at, id)"
    )
    op.execute("""
    CREATE TABLE assistant_citations (
        message_id UUID NOT NULL,
        reference VARCHAR(12) NOT NULL,
        document_id UUID NOT NULL,
        version_id UUID NOT NULL,
        snapshot JSONB NOT NULL,
        CONSTRAINT pk_assistant_citations PRIMARY KEY (message_id, reference),
        CONSTRAINT fk_assistant_citations_message_id_assistant_messages FOREIGN KEY(message_id)
            REFERENCES assistant_messages (id) ON DELETE CASCADE,
        CONSTRAINT fk_assistant_citations_document_id_tender_documents FOREIGN KEY(document_id)
            REFERENCES tender_documents (id) ON DELETE CASCADE,
        CONSTRAINT fk_assistant_citations_version_id_document_versions FOREIGN KEY(version_id)
            REFERENCES document_versions (id) ON DELETE CASCADE
    )
    """)


def downgrade() -> None:
    op.drop_table("assistant_citations")
    op.drop_table("assistant_messages")
    op.drop_table("assistant_conversations")
