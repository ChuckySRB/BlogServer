"""SQLAlchemy engine + session wiring.

Kept deliberately small: one engine, one scoped session, and a
`init_app` hook that installs a teardown so sessions don't leak between
requests. No Flask-SQLAlchemy — the app is small enough that raw
SQLAlchemy is clearer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker

if TYPE_CHECKING:
    from flask import Flask


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


_engine = None
SessionLocal: scoped_session | None = None


def init_app(app: "Flask") -> None:
    """Initialize the engine + session factory from app config."""

    global _engine, SessionLocal

    url = app.config["DATABASE_URL"]
    connect_args: dict[str, object] = {}
    if url.startswith("sqlite"):
        # SQLite + threaded WSGI servers need this. It is safe here
        # because we use scoped_session and tear the session down after
        # each request.
        connect_args["check_same_thread"] = False

    _engine = create_engine(url, future=True, connect_args=connect_args)
    SessionLocal = scoped_session(
        sessionmaker(bind=_engine, autoflush=False, expire_on_commit=False, future=True)
    )

    @app.teardown_appcontext
    def _remove_session(exc: BaseException | None = None) -> None:  # noqa: ARG001
        if SessionLocal is not None:
            SessionLocal.remove()


def get_engine():
    if _engine is None:
        raise RuntimeError("db.init_app() has not been called yet")
    return _engine


def get_session():
    if SessionLocal is None:
        raise RuntimeError("db.init_app() has not been called yet")
    return SessionLocal()


def create_all() -> None:
    """Create every table defined on `Base.metadata`."""
    # Import models so their tables are registered on Base.metadata.
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=get_engine())
