"""Store immutable private requirement reviews and assessments."""

from alembic import op

revision = "0011_private_eligibility"
down_revision = "0010_tender_assistant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE local_requirement_revisions (
        tender_id UUID NOT NULL,
        reviewer_id UUID,
        revision INTEGER NOT NULL,
        stage VARCHAR(12) NOT NULL,
        source_fingerprint VARCHAR(64) NOT NULL,
        contents JSONB NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_local_requirement_revisions PRIMARY KEY (id),
        CONSTRAINT uq_local_requirement_revisions_tender_id_revision UNIQUE (tender_id, revision),
        CONSTRAINT ck_local_requirement_revisions_valid_stage CHECK (stage IN
            ('extracted','reviewed')),
        CONSTRAINT fk_local_requirement_revisions_tender_id_tenders FOREIGN KEY(tender_id)
            REFERENCES tenders (id) ON DELETE CASCADE,
        CONSTRAINT fk_local_requirement_revisions_reviewer_id_users FOREIGN KEY(reviewer_id)
            REFERENCES users (id) ON DELETE SET NULL
    )
    """)
    op.execute("""
    CREATE TABLE local_eligibility_assessments (
        profile_id UUID NOT NULL,
        tender_id UUID NOT NULL,
        review_id UUID NOT NULL,
        profile_version INTEGER NOT NULL,
        rules_version VARCHAR(30) NOT NULL,
        fingerprint VARCHAR(64) NOT NULL,
        result JSONB NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        CONSTRAINT pk_local_eligibility_assessments PRIMARY KEY (id),
        CONSTRAINT uq_local_eligibility_assessments_profile_id_fingerprint UNIQUE (profile_id,
            fingerprint),
        CONSTRAINT fk_local_eligibility_assessments_profile_id_business_profiles FOREIGN
            KEY(profile_id) REFERENCES business_profiles (id) ON DELETE CASCADE,
        CONSTRAINT fk_local_eligibility_assessments_tender_id_tenders FOREIGN KEY(tender_id)
            REFERENCES tenders (id) ON DELETE CASCADE,
        CONSTRAINT fk_local_eligibility_assessments_review_id_local_requir_7981 FOREIGN
            KEY(review_id) REFERENCES local_requirement_revisions (id) ON DELETE CASCADE
    )
    """)
    op.execute(
        "CREATE INDEX ix_local_assessment_profile_tender_time ON local_eligibility_assessments "
        "(profile_id, tender_id, created_at)"
    )


def downgrade() -> None:
    op.drop_table("local_eligibility_assessments")
    op.drop_table("local_requirement_revisions")
