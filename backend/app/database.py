import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import inspect, text
from sqlmodel import SQLModel, Session, create_engine

# Load backend/.env no matter which folder uvicorn is started from.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Bump when table layouts change incompatibly. Local SQLite databases from an older
# layout are rebuilt on startup. Adding columns does NOT need a bump: missing columns
# are added in place by _add_missing_columns, so collected data is kept.
SCHEMA_VERSION = 2

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./upstream.db")
IS_SQLITE = DATABASE_URL.startswith("sqlite")
connect_args = {"check_same_thread": False} if IS_SQLITE else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)


def create_db_and_tables(bind=None):
    from . import models  # noqa: F401  (register tables)

    bind = bind or engine
    if IS_SQLITE or str(bind.url).startswith("sqlite"):
        with bind.begin() as conn:
            version = conn.execute(text("PRAGMA user_version")).scalar() or 0
            if version != SCHEMA_VERSION:
                SQLModel.metadata.drop_all(conn)
                for legacy in ("trend", "sourceitem"):
                    conn.execute(text(f"DROP TABLE IF EXISTS {legacy}"))
                SQLModel.metadata.create_all(conn)
                conn.execute(text(f"PRAGMA user_version = {SCHEMA_VERSION}"))
                return
    SQLModel.metadata.create_all(bind)
    _add_missing_columns(bind)


def _add_missing_columns(bind):
    """Add columns that newer models define but an existing table lacks."""
    inspector = inspect(bind)
    with bind.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                continue
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing:
                    continue
                ddl_type = column.type.compile(dialect=bind.dialect)
                default = column.default.arg if column.default is not None and not callable(column.default.arg) else None
                literal = "''" if isinstance(default, str) else (str(int(default)) if isinstance(default, (bool, int)) else None)
                clause = f" NOT NULL DEFAULT {literal}" if literal is not None else ""
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl_type}{clause}'))


def get_session():
    with Session(engine) as session:
        yield session
