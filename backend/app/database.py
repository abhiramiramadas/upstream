import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text
from sqlmodel import SQLModel, Session, create_engine

# Load backend/.env no matter which folder uvicorn is started from.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

# Bump when table layouts change. Local SQLite databases from an older layout
# are rebuilt on startup (they only ever held sample data or re-collectable items).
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


def get_session():
    with Session(engine) as session:
        yield session
