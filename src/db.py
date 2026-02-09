import os
from functools import lru_cache
from typing import Any, Dict

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, Result
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker


class DatabaseError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise DatabaseError("DATABASE_URL environment variable is required")

    try:
        engine = create_engine(database_url, pool_pre_ping=True)
    except SQLAlchemyError as exc:
        raise DatabaseError(f"Failed to create engine: {exc}") from exc

    return engine


def fetch_all(query: str, params: Dict[str, Any] | None = None) -> list[Dict[str, Any]]:
    engine = get_engine()
    with engine.connect() as conn:
        result: Result = conn.execute(text(query), params or {})
        columns = result.keys()
        rows = [dict(zip(columns, row)) for row in result]
    return rows


def fetch_one(query: str, params: Dict[str, Any] | None = None) -> Dict[str, Any] | None:
    rows = fetch_all(query + " LIMIT 1", params)
    return rows[0] if rows else None
