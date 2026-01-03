"""
database.py
-----------
SQLAlchemy engine + session factory.

Key design decisions:
  - DATABASE_URL is read from .env so swapping SQLite → PostgreSQL requires
    only a one-line env change (no code edits).
  - connect_args={"check_same_thread": False} is SQLite-specific; it lets
    FastAPI's async worker threads share the same connection safely.
  - get_db() is a FastAPI dependency injected into route handlers via
    Depends(get_db).  The try/finally guarantees the session is always
    closed — even on exceptions — preventing connection leaks.
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./analytics.db")

# SQLite requires check_same_thread=False for multi-threaded WSGI/ASGI servers.
# PostgreSQL/MySQL don't need this kwarg — so we only add it for SQLite.
_connect_args = {"check_same_thread": False} if "sqlite" in DATABASE_URL else {}

engine = create_engine(DATABASE_URL, connect_args=_connect_args)

# autocommit=False  → we control transactions explicitly (safer for writes)
# autoflush=False   → prevents premature SQL flushes inside a request
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Shared declarative base — all ORM models inherit from this."""
    pass


def get_db():
    """
    FastAPI dependency that yields a database session.

    Usage in a route:
        @router.get("/items")
        def list_items(db: Session = Depends(get_db)):
            return db.query(Item).all()
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
