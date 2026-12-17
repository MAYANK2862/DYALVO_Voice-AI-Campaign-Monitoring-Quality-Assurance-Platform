"""PostgreSQL connection pool and query execution utilities."""

from contextlib import contextmanager
from typing import Any, Optional, Sequence
import logging

import pandas as pd
import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor, execute_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from config import DB_CONFIG

logger = logging.getLogger(__name__)

_connection_pool: Optional[pool.SimpleConnectionPool] = None
_sqlalchemy_engine: Optional[Engine] = None


def get_connection_string() -> str:
    """Build SQLAlchemy PostgreSQL connection URI."""
    return (
        f"postgresql+psycopg2://{DB_CONFIG.user}:{DB_CONFIG.password}"
        f"@{DB_CONFIG.host}:{DB_CONFIG.port}/{DB_CONFIG.dbname}"
    )


def get_engine() -> Engine:
    """Return a cached SQLAlchemy engine for pandas read_sql operations."""
    global _sqlalchemy_engine
    if _sqlalchemy_engine is None:
        _sqlalchemy_engine = create_engine(
            get_connection_string(),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )
    return _sqlalchemy_engine


def _get_pool() -> pool.SimpleConnectionPool:
    """Lazily initialize and return the psycopg2 connection pool."""
    global _connection_pool
    if _connection_pool is None:
        _connection_pool = pool.SimpleConnectionPool(
            minconn=1,
            maxconn=10,
            host=DB_CONFIG.host,
            port=DB_CONFIG.port,
            dbname=DB_CONFIG.dbname,
            user=DB_CONFIG.user,
            password=DB_CONFIG.password,
        )
    return _connection_pool


@contextmanager
def get_db_connection():
    """Yield a PostgreSQL connection from the pool with safe commit/rollback."""
    conn_pool = _get_pool()
    conn = conn_pool.getconn()
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        logger.exception("Database transaction failed: %s", exc)
        raise
    finally:
        conn_pool.putconn(conn)


def test_connection() -> tuple[bool, str]:
    """Verify PostgreSQL connectivity and return status message."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                version = cur.fetchone()[0]
        return True, str(version)
    except Exception as exc:
        return False, str(exc)


def fetch_df(query: str, params: Optional[dict[str, Any] | Sequence[Any]] = None) -> pd.DataFrame:
    """Execute a SELECT query and return results as a Pandas DataFrame."""
    try:
        engine = get_engine()
        stmt = text(query) if isinstance(query, str) else query
        with engine.connect() as conn:
            return pd.read_sql_query(stmt, conn, params=params)
    except Exception as exc:
        logger.exception("Query failed: %s", exc)
        raise RuntimeError(f"Database read failed: {exc}") from exc


def fetch_all(query: str, params: Optional[Sequence[Any] | dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Execute a SELECT query and return a list of dictionary rows."""
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(row) for row in cur.fetchall()]


def fetch_one(query: str, params: Optional[Sequence[Any] | dict[str, Any]] = None) -> Optional[dict[str, Any]]:
    """Execute a SELECT query and return a single dictionary row or None."""
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            row = cur.fetchone()
            return dict(row) if row else None


def execute_query(query: str, params: Optional[Sequence[Any] | dict[str, Any]] = None) -> int:
    """Execute an INSERT, UPDATE, or DELETE statement and return affected row count."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, params)
            return cur.rowcount


def execute_returning_one(
    query: str, params: Optional[Sequence[Any] | dict[str, Any]] = None
) -> Optional[dict[str, Any]]:
    """Execute an INSERT/UPDATE ... RETURNING query and return the resulting row."""
    with get_db_connection() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(query, params)
            row = cur.fetchone()
            return dict(row) if row else None


def bulk_insert(query: str, rows: list[tuple[Any, ...]], page_size: int = 1000) -> int:
    """Efficiently bulk insert rows using psycopg2 execute_values."""
    if not rows:
        return 0
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            execute_values(cur, query, rows, page_size=page_size)
    return len(rows)


def initialize_schema(schema_path: str) -> None:
    """Run a SQL schema script against the configured database."""
    with open(schema_path, "r", encoding="utf-8") as f:
        sql_script = f.read()
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql_script)
