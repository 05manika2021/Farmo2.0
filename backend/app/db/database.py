import logging

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings

logger = logging.getLogger("farmo.db")

Base = declarative_base()

# Render/Supabase hand out "postgres://..." URLs. SQLAlchemy 2.x only knows
# "postgresql://", so normalise the scheme before the URL reaches create_engine.
_database_url = settings.DATABASE_URL
if _database_url.startswith("postgres://"):
    _database_url = "postgresql://" + _database_url[len("postgres://"):]

connect_args = {}
if _database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False

try:
    engine = create_engine(
        _database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
except ModuleNotFoundError as exc:
    # Missing driver (e.g. psycopg2) is a deployment problem, not a code bug.
    # Log the module name only: the driver message can embed the DB password.
    logger.error(
        "Cannot create database engine: missing driver for %s (%s). "
        "Add the PostgreSQL driver to backend/requirements.txt and redeploy.",
        _database_url.split(":", 1)[0],
        exc.name,
    )
    raise RuntimeError(
        "DATABASE_URL points at PostgreSQL but no PostgreSQL driver is "
        "installed. Add psycopg2-binary to backend/requirements.txt and redeploy."
    ) from exc

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
