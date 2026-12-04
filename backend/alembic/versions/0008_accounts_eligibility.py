"""Add accounts, sessions, profiles and versioned eligibility assessments."""

from alembic import op

revision = "0008_accounts_eligibility"
down_revision = "0007_ai_intelligence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE users (
            email VARCHAR(254) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            full_name VARCHAR(120) NOT NULL,
            role VARCHAR(12) DEFAULT 'user' NOT NULL,
            account_type VARCHAR(20) DEFAULT 'individual' NOT NULL,
            status VARCHAR(12) DEFAULT 'active' NOT NULL,
            verified_at TIMESTAMP WITH TIME ZONE,
            last_login_at TIMESTAMP WITH TIME ZONE,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_users PRIMARY KEY (id),
            CONSTRAINT ck_users_role CHECK (role IN ('user', 'admin')),
            CONSTRAINT ck_users_account_type
                CHECK ( account_type IN ('individual', 'owner', 'representative')),
            CONSTRAINT ck_users_status CHECK (status IN ('active', 'disabled')),
            CONSTRAINT uq_users_email UNIQUE (email)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE user_sessions (
            user_id UUID NOT NULL,
            refresh_hash VARCHAR(64) NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            revoked_at TIMESTAMP WITH TIME ZONE,
            last_seen_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_user_sessions PRIMARY KEY (id),
            CONSTRAINT fk_user_sessions_user_id_users FOREIGN KEY(user_id)
                REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_user_sessions_user_id ON user_sessions (user_id)")
    op.execute(
        """
        CREATE TABLE used_refresh_tokens (
            session_id UUID NOT NULL,
            digest VARCHAR(64) NOT NULL,
            CONSTRAINT pk_used_refresh_tokens PRIMARY KEY (session_id, digest),
            CONSTRAINT fk_used_refresh_tokens_session_id_user_sessions FOREIGN KEY(session_id)
                REFERENCES user_sessions (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE TABLE account_tokens (
            user_id UUID NOT NULL,
            kind VARCHAR(10) NOT NULL,
            digest VARCHAR(64) NOT NULL,
            expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_account_tokens PRIMARY KEY (id),
            CONSTRAINT ck_account_tokens_kind CHECK (kind IN ('verify', 'reset')),
            CONSTRAINT uq_account_tokens_user_id_kind UNIQUE (user_id, kind),
            CONSTRAINT fk_account_tokens_user_id_users FOREIGN KEY(user_id)
                REFERENCES users (id) ON DELETE CASCADE,
            CONSTRAINT uq_account_tokens_digest UNIQUE (digest)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE business_profiles (
            user_id UUID NOT NULL,
            version INTEGER DEFAULT '1' NOT NULL,
            data JSONB NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_business_profiles PRIMARY KEY (id),
            CONSTRAINT ck_business_profiles_positive_version CHECK (version > 0),
            CONSTRAINT uq_business_profiles_user_id UNIQUE (user_id),
            CONSTRAINT fk_business_profiles_user_id_users FOREIGN KEY(user_id)
                REFERENCES users (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        """
        CREATE TABLE saved_tenders (
            user_id UUID NOT NULL,
            tender_id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_saved_tenders PRIMARY KEY (user_id, tender_id),
            CONSTRAINT fk_saved_tenders_user_id_users FOREIGN KEY(user_id)
                REFERENCES users (id) ON DELETE CASCADE,
            CONSTRAINT fk_saved_tenders_tender_id_tenders FOREIGN KEY(tender_id)
                REFERENCES tenders (id) ON DELETE CASCADE
        )
        """
    )
    op.execute("CREATE INDEX ix_saved_tenders_user_created ON saved_tenders (user_id, created_at)")
    op.execute(
        """
        CREATE TABLE eligibility_releases (
            tender_id UUID NOT NULL,
            analysis_id UUID,
            revision INTEGER NOT NULL,
            source_fingerprint VARCHAR(64) NOT NULL,
            evidence JSONB NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_eligibility_releases PRIMARY KEY (id),
            CONSTRAINT uq_eligibility_releases_tender_id_revision UNIQUE (tender_id, revision),
            CONSTRAINT fk_eligibility_releases_tender_id_tenders FOREIGN KEY(tender_id)
                REFERENCES tenders (id) ON DELETE CASCADE,
            CONSTRAINT fk_eligibility_releases_analysis_id_tender_analyses FOREIGN KEY(analysis_id)
                REFERENCES tender_analyses (id) ON DELETE RESTRICT
        )
        """
    )
    op.execute(
        """
        CREATE TABLE eligibility_assessments (
            profile_id UUID NOT NULL,
            tender_id UUID NOT NULL,
            release_id UUID NOT NULL,
            profile_version INTEGER NOT NULL,
            rules_version VARCHAR(24) NOT NULL,
            fingerprint VARCHAR(64) NOT NULL,
            result JSONB NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_eligibility_assessments PRIMARY KEY (id),
            CONSTRAINT uq_eligibility_assessments_profile_id_tender_id_fingerprint
                UNIQUE ( profile_id, tender_id, fingerprint),
            CONSTRAINT fk_eligibility_assessments_profile_id_business_profiles
                FOREIGN KEY(profile_id)
                REFERENCES business_profiles (id) ON DELETE CASCADE,
            CONSTRAINT fk_eligibility_assessments_tender_id_tenders FOREIGN KEY(tender_id)
                REFERENCES tenders (id) ON DELETE CASCADE,
            CONSTRAINT fk_eligibility_assessments_release_id_eligibility_releases
                FOREIGN KEY(release_id)
                REFERENCES eligibility_releases (id) ON DELETE CASCADE
        )
        """
    )
    op.execute(
        "CREATE INDEX ix_eligibility_assessments_profile_created "
        "ON eligibility_assessments (profile_id, created_at)"
    )
    op.execute(
        """
        CREATE TABLE checklist_progress (
            assessment_id UUID NOT NULL,
            item_id VARCHAR(80) NOT NULL,
            status VARCHAR(24) NOT NULL,
            notes VARCHAR(500),
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            CONSTRAINT pk_checklist_progress PRIMARY KEY (assessment_id, item_id),
            CONSTRAINT fk_checklist_progress_assessment_id_eligibility_assessments
                FOREIGN KEY(assessment_id)
                REFERENCES eligibility_assessments (id) ON DELETE CASCADE
        )
        """
    )


def downgrade() -> None:
    op.drop_table("checklist_progress")
    op.drop_table("eligibility_assessments")
    op.drop_table("eligibility_releases")
    op.drop_table("saved_tenders")
    op.drop_table("business_profiles")
    op.drop_table("account_tokens")
    op.drop_table("used_refresh_tokens")
    op.drop_table("user_sessions")
    op.drop_table("users")
