"""Alembic setup: connects to the database and runs the migration files."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection

from embr_api.core.config import get_settings
from embr_api.core.database import asyncpg_url, create_engine
from embr_api.models.base import Base

config = context.config

if config.config_file_name is not None:
    # Keep loggers that already exist working: the tests run migrations in the same
    # process as the app, and its warnings must still be seen there
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# The tables Alembic compares against when it writes a new migration
target_metadata = Base.metadata


def database_url() -> str:
    """Use the address set on the config (tests do this), else the app settings.
    Hosts' standard addresses (like Neon's) are turned into the asyncpg form."""
    return asyncpg_url(config.get_main_option("sqlalchemy.url") or get_settings().database_url)


def run_migrations_offline() -> None:
    """Write the SQL out without connecting to a database."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    # The same connection setup as the app, so Neon's pooled address works here too
    connectable = create_engine(database_url(), poolclass=pool.NullPool)

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Connect to the database and apply the migrations."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
