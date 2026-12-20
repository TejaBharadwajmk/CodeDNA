import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "codedna.db"

_ENGINE_LOCK = threading.Lock()
_ENGINES: dict[str, Engine] = {}
_SESSION_FACTORIES: dict[str, sessionmaker[Session]] = {}


def get_db_path() -> Path:
    """Resolve the active SQLite file path when using local SQLite mode."""
    configured = os.getenv("CODEDNA_DB_PATH")
    if configured:
        return Path(configured)
    return DEFAULT_DB_PATH


def get_database_url() -> str:
    """
    Resolve the SQLAlchemy database URL.

    Priority:
      1. DATABASE_URL (supports PostgreSQL `postgresql+psycopg://...` or SQLite)
      2. CODEDNA_DB_PATH (converted to `sqlite:///...`)
      3. Default local `backend/codedna.db`
    """
    configured_url = os.getenv("DATABASE_URL")
    if configured_url and configured_url.strip():
        url = configured_url.strip()
        # Normalize plain `postgresql://` or `postgres://` to psycopg v3 driver
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    db_path = get_db_path().resolve()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db_path.as_posix()}"


def is_sqlite_url(url: str | None = None) -> bool:
    return (url or get_database_url()).startswith("sqlite:")


def _configure_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def get_engine(url: str | None = None) -> Engine:
    """Return a cached SQLAlchemy Engine configured with pooling and timeouts."""
    resolved_url = url or get_database_url()
    with _ENGINE_LOCK:
        existing = _ENGINES.get(resolved_url)
        if existing is not None:
            return existing

        if is_sqlite_url(resolved_url):
            engine = create_engine(
                resolved_url,
                connect_args={"timeout": 5.0, "check_same_thread": False},
                poolclass=NullPool,
                future=True,
            )
            event.listen(engine, "connect", _configure_sqlite_pragma)
        else:
            pool_size = int(os.getenv("CODEDNA_DB_POOL_SIZE", "5"))
            max_overflow = int(os.getenv("CODEDNA_DB_MAX_OVERFLOW", "10"))
            pool_timeout = int(os.getenv("CODEDNA_DB_POOL_TIMEOUT", "10"))
            pool_recycle = int(os.getenv("CODEDNA_DB_POOL_RECYCLE", "1800"))
            connect_timeout = int(os.getenv("CODEDNA_DB_CONNECT_TIMEOUT", "5"))
            engine = create_engine(
                resolved_url,
                pool_size=pool_size,
                max_overflow=max_overflow,
                pool_timeout=pool_timeout,
                pool_recycle=pool_recycle,
                pool_pre_ping=True,
                connect_args={"connect_timeout": connect_timeout},
                future=True,
            )

        _ENGINES[resolved_url] = engine
        _SESSION_FACTORIES[resolved_url] = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        return engine


@contextmanager
def get_session(url: str | None = None) -> Iterator[Session]:
    """Provide a transactional SQLAlchemy Session."""
    resolved_url = url or get_database_url()
    get_engine(resolved_url)
    factory = _SESSION_FACTORIES[resolved_url]
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_health() -> bool:
    """Verify live database connectivity with a lightweight SELECT 1 probe."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def dispose_all_engines() -> None:
    """Gracefully dispose all cached SQLAlchemy connection pools (used on shutdown)."""
    with _ENGINE_LOCK:
        for engine in _ENGINES.values():
            engine.dispose()
        _ENGINES.clear()
        _SESSION_FACTORIES.clear()
