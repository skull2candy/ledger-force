"""SaaS security hardening: lockouts, invitations, governance settings, audit hash chain, and Postgres RLS."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "20261203_0010"
down_revision: str | None = "20261202_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

GENESIS_HASH = "0" * 64
RLS_TABLES = (
    "companies",
    "financial_years",
    "vouchers",
    "voucher_lines",
    "journal_entries",
    "audit_logs",
    "organization_settings",
    "organization_invitations",
)


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    # 1. User security & activity tracking columns
    op.add_column(
        "users",
        sa.Column(
            "failed_login_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_login_ip", sa.String(length=64), nullable=True))
    op.add_column("users", sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Organization governance settings
    op.create_table(
        "organization_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column(
            "plan_tier",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'starter'"),
        ),
        sa.Column(
            "subscription_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'active'"),
        ),
        sa.Column("max_companies", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("max_users", sa.Integer(), nullable=False, server_default=sa.text("25")),
        sa.Column(
            "require_mfa_for_admins",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "require_maker_checker_vouchers",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "maker_checker_threshold",
            sa.Numeric(18, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "data_retention_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("2555"),
        ),
        sa.Column(
            "session_idle_timeout_minutes",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("480"),
        ),
        sa.Column("billing_email", sa.String(length=320), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", name="uq_organization_settings_org_id"),
    )
    op.create_index(
        "ix_organization_settings_organization_id",
        "organization_settings",
        ["organization_id"],
        unique=True,
    )

    # 3. Organization onboarding invitations
    op.create_table(
        "organization_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column(
            "role",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'org_member'"),
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.String(length=24),
            nullable=False,
            server_default=sa.text("'PENDING'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_organization_invitations_organization_id",
        "organization_invitations",
        ["organization_id"],
    )
    op.create_index("ix_organization_invitations_email", "organization_invitations", ["email"])
    op.create_index(
        "ix_organization_invitations_token_hash",
        "organization_invitations",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_org_invitations_org_email",
        "organization_invitations",
        ["organization_id", "email"],
    )

    # 4. Audit log cryptographic integrity columns & indexes
    op.add_column(
        "audit_logs",
        sa.Column(
            "sequence_no",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.add_column(
        "audit_logs",
        sa.Column(
            "prev_event_hash",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text(f"'{GENESIS_HASH}'"),
        ),
    )
    op.add_column(
        "audit_logs",
        sa.Column(
            "event_hash",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("''"),
        ),
    )

    if is_pg:
        op.execute(
            """
            WITH numbered AS (
                SELECT id, ROW_NUMBER() OVER (PARTITION BY organization_id ORDER BY created_at ASC, id ASC) AS seq
                FROM audit_logs
            )
            UPDATE audit_logs a
            SET sequence_no = numbered.seq
            FROM numbered
            WHERE a.id = numbered.id;
            """
        )
        op.execute(
            """
            INSERT INTO organization_settings (id, organization_id)
            SELECT gen_random_uuid(), o.id
            FROM organizations o
            WHERE NOT EXISTS (
                SELECT 1 FROM organization_settings s WHERE s.organization_id = o.id
            );
            """
        )

    op.create_index(
        "ix_audit_logs_org_entity",
        "audit_logs",
        ["organization_id", "entity_type", "entity_id"],
    )
    op.create_unique_constraint(
        "uq_audit_logs_org_seq",
        "audit_logs",
        ["organization_id", "sequence_no"],
    )

    # 5. PostgreSQL defense-in-depth: append-only trigger on audit_logs & tenant RLS policies
    if is_pg:
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'audit_logs is append-only and immutable';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_audit_logs_immutable
            BEFORE UPDATE OR DELETE ON audit_logs
            FOR EACH ROW
            EXECUTE FUNCTION prevent_audit_log_mutation();
            """
        )
        for table in RLS_TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
            op.execute(
                f"""
                CREATE POLICY tenant_isolation_policy_{table} ON {table}
                USING (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
                )
                WITH CHECK (
                    NULLIF(current_setting('app.current_organization_id', true), '') IS NULL
                    OR organization_id = NULLIF(current_setting('app.current_organization_id', true), '')::uuid
                );
                """
            )


def downgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        for table in reversed(RLS_TABLES):
            op.execute(f"DROP POLICY IF EXISTS tenant_isolation_policy_{table} ON {table};")
            op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
        op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;")
        op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation();")

    op.drop_constraint("uq_audit_logs_org_seq", "audit_logs", type_="unique")
    op.drop_index("ix_audit_logs_org_entity", table_name="audit_logs")
    op.drop_column("audit_logs", "event_hash")
    op.drop_column("audit_logs", "prev_event_hash")
    op.drop_column("audit_logs", "sequence_no")

    op.drop_index("ix_org_invitations_org_email", table_name="organization_invitations")
    op.drop_index("ix_organization_invitations_token_hash", table_name="organization_invitations")
    op.drop_index("ix_organization_invitations_email", table_name="organization_invitations")
    op.drop_index("ix_organization_invitations_organization_id", table_name="organization_invitations")
    op.drop_table("organization_invitations")

    op.drop_index("ix_organization_settings_organization_id", table_name="organization_settings")
    op.drop_table("organization_settings")

    op.drop_column("users", "anonymized_at")
    op.drop_column("users", "last_login_ip")
    op.drop_column("users", "last_login_at")
    op.drop_column("users", "locked_until")
    op.drop_column("users", "failed_login_attempts")
