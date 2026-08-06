import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


def run_migrations_offline() -> None:
    context.configure(url=settings.resolved_database_url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # `resolved_database_url`, not `database_url`. The worker runs `alembic upgrade head` before it
    # starts, and in ECS the connection details arrive as discrete DATABASE_* values while
    # `database_url` still holds its localhost default. Reading the raw attribute here pointed
    # migrations at localhost inside the Fargate task and took the deployment down at boot.
    url = config.get_main_option("sqlalchemy.url") or settings.resolved_database_url
    connectable = create_engine(url)
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
