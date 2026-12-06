"""Database connection: engine, session factory, Base class, and the get_db dependency."""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import DATABASE_URL

engine_options = {}
if DATABASE_URL.startswith("sqlite"):
    # Only used by the tests (in-memory SQLite). One shared connection keeps the data alive.
    engine_options = {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool,
    }
else:
    # MySQL closes idle connections; pre_ping checks a connection is alive before using it.
    engine_options = {"pool_pre_ping": True}

engine = create_engine(DATABASE_URL, **engine_options)

# Each request gets its own session (a "conversation" with the database).
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

# All ORM models inherit from this class.
Base = declarative_base()


def get_db():
    """FastAPI dependency: give a route a DB session, and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
