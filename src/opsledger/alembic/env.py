"""
Reads DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD from the environment.
So when you run migrations manually or in a release job with opsledger_migrator, 
it connects with migration privileges without hardcoding credentials
"""

from logging.config import fileConfig
import os
from pathlib import Path
import sys
from urllib.parse import quote_plus

from alembic import context
from sqlalchemy import engine_from_config, pool

SRC_DIR = Path(__file__).resolve().parents[2]
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from opsledger import db, models  # noqa: E402, F401 - registers ORM tables on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = db.Base.metadata


def _build_migration_url() -> str:
    host = os.getenv("DB_HOST", "mysql.database-dev.svc.cluster.local")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "opsledger_dev")
    user = os.getenv("DB_USER", "opsledger_migrator")
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url") or _build_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = _build_migration_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()