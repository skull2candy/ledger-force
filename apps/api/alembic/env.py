"""Alembic migration environment configuration."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.database import Base
from app.modules.audit import models as _audit_models  # noqa: F401
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.banking import models as _banking_models  # noqa: F401
from app.modules.companies import models as _company_models  # noqa: F401
from app.modules.costing import models as _costing_models  # noqa: F401
from app.modules.gst import models as _gst_models  # noqa: F401
from app.modules.inventory import models as _inventory_models  # noqa: F401
from app.modules.ledger import models as _ledger_models  # noqa: F401
from app.modules.manufacturing import models as _manufacturing_models  # noqa: F401
from app.modules.masters import models as _masters_models  # noqa: F401
from app.modules.payroll import models as _payroll_models  # noqa: F401
from app.modules.reports import models as _reports_models  # noqa: F401
from app.modules.tds import models as _tds_models  # noqa: F401
from app.modules.tenants import models as _tenant_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Resolve database URL from application settings."""
    return get_settings().database_url


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without a live DB connection."""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode with a live DB engine."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = get_database_url()

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
