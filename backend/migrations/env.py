"""Alembic environment for the configured local database."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from logging.config import fileConfig
from typing import Any

from alembic import context
from sqlalchemy.pool import NullPool

from backend.app.storage.database import DEFAULT_DATABASE_URL, build_engine
from backend.app.storage.models import Base

# Importing the C1 mappings registers the Term 1 tables on the same metadata so
# that `alembic check` (and read-only startup verification) compares the full
# expected schema, not only the legacy monitoring tables.
from backend.app.term1 import models as _term1_models  # noqa: F401  (side effect)
import backend.app.term1_c2_documents.models as _term1_c2_document_models  # noqa: F401 (side effect)

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    return (
        config.attributes.get("database_url")
        or os.environ.get("CARDIOASSIST_DATABASE_URL")
        or config.get_main_option("sqlalchemy.url")
        or DEFAULT_DATABASE_URL
    )


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    supplied_connection = config.attributes.get("connection")
    if supplied_connection is not None:
        _run_with_connection(supplied_connection)
        return

    engine = build_engine(_database_url(), poolclass=NullPool)
    try:
        with engine.connect() as connection:
            _run_with_connection(connection)
    finally:
        engine.dispose()


@contextmanager
def _foreign_keys_off(connection: Any) -> Iterator[None]:
    """Disable SQLite foreign-key enforcement for one migration run.

    ``PRAGMA foreign_keys`` is a per-connection setting that SQLite silently
    ignores inside a transaction, and Alembic's ``autocommit_block()`` closes
    the surrounding migration transaction before entering the block - which
    would let a revision's DDL commit *before* its ``alembic_version`` stamp
    (the premature-commit window). Enforcement is therefore owned here, at the
    environment boundary, instead of by any revision:

    * before any migration runs (so no revision transaction is open): set the
      pragma OFF and commit it, leaving the connection out of a transaction so a
      revision can open its own and Alembic can own the commit that carries both
      the schema delta and the stamp;
    * after the run, on the success path and on the failure path alike: end any
      surviving revision transaction (rollback is a no-op when it already
      committed), restore the pragma, commit, and hand the caller a connection
      that is again out of a transaction - the same state it had on entry.

    Nothing else is altered, and no revision may stamp, repair or accept an
    inconsistent database in the process.
    """
    if connection.dialect.name != "sqlite":
        yield
        return
    dbapi = connection.connection.driver_connection
    if not isinstance(dbapi, sqlite3.Connection):
        raise TypeError(
            "SQLite migrations require a DBAPI sqlite3 connection so the "
            "foreign-key boundary and the revisions share one handle."
        )
    if dbapi.in_transaction:  # pragma: no cover - guarded by the caller
        raise RuntimeError(
            "SQLite migrations require a connection at a transaction boundary; "
            "the environment must own the transaction so a revision's DDL and "
            "its stamp commit together."
        )
    dbapi.execute("PRAGMA foreign_keys=OFF")
    dbapi.commit()
    try:
        yield
    finally:
        if dbapi.in_transaction:
            dbapi.rollback()
        dbapi.execute("PRAGMA foreign_keys=ON")
        dbapi.commit()


def _run_with_connection(connection: Any) -> None:
    # An externally supplied connection is supported, but only at a transaction
    # boundary: if the caller already opened one, Alembic would treat the run as
    # living inside an external transaction (no per-revision transaction, and no
    # single commit carrying the DDL *and* the stamp). Refusing is the only
    # faithful option - committing or rolling back the caller's work here would
    # silently change its meaning.
    if connection.in_transaction():
        raise RuntimeError(
            "Externally supplied migration connections must not be inside a "
            "transaction: the revision's schema delta and its alembic_version "
            "stamp have to commit in one transaction owned by this environment."
        )
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=connection.dialect.name == "sqlite",
        # SQLite's DBAPI driver defers BEGIN until the first write, so Alembic's
        # default (transactional_ddl=False) would let a revision's DDL commit
        # independently of the alembic_version update: if the process dies in
        # between, the schema is migrated but the stamp still points at the
        # parent revision (the schema/stamp failure window). Declaring SQLite
        # transactional here makes every revision's DDL and its stamp share one
        # transaction. Revisions must not commit that transaction themselves
        # (no COMMIT/ROLLBACK, no ``autocommit_block()``); cross-transaction
        # connection state such as foreign-key enforcement is handled by
        # ``_foreign_keys_off`` around the whole run.
        transactional_ddl=connection.dialect.name == "sqlite",
        # One real transaction per revision: a revision's DDL and the
        # alembic_version update for that same revision commit together, so a
        # multi-revision upgrade (08 -> 09 -> 10) can never stamp a revision
        # whose schema was not committed.
        transaction_per_migration=connection.dialect.name == "sqlite",
    )
    with _foreign_keys_off(connection), context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
