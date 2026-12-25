"""Alembic environment. The URL comes from the application settings, never from alembic.ini."""

from alembic import context

from doceval.db import get_engine
from doceval.models import Base

if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")

with get_engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
