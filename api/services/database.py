import os
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError, OperationalError, DisconnectionError, TimeoutError
from ..utils.logger import get_structured_logger
from ..utils.db_utils import retry_with_backoff

logger = get_structured_logger()

"""
# Log the original database URL (with password masked)
masked_url = DATABASE_URL
if ":" in masked_url and "@" in masked_url:
    # Mask password in URL for logging
    parts = masked_url.split("@")
    credentials = parts[0].split(":")
    if len(credentials) > 2:
        # Format is protocol://username:password@host
        masked_url = f"{credentials[0]}:{credentials[1]}:****@{parts[1]}"
    else:
        # Format is username:password@host
        masked_url = f"{credentials[0]}:****@{parts[1]}"

logger.debug("Original DATABASE_URL masked for logging", operation="database_init", database_url=masked_url)
"""

DB_USERNAME = os.environ.get("DB_USERNAME")
DB_PASSWORD = os.environ.get("DB_PASSWORD")
DB_HOST = os.environ.get("DB_HOST")
DB_PORT = os.environ.get("DB_PORT")
DB_NAME = os.environ.get("DB_NAME")

engine = create_engine(f"postgresql://{DB_USERNAME}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

@retry_with_backoff(
    max_retries=5,
    max_backoff=15,
    base_delay=0.1,
    retryable_exceptions=(
        SQLAlchemyError,
        OperationalError,
        DisconnectionError,
        TimeoutError,
        ConnectionError,
    )
)
def _create_db_session():
    """Create a new database session with retry logic"""
    logger.debug("Creating new database session", operation="create_db_session")
    db = SessionLocal()
    # Verify connection is active with a simple query
    db.execute(text('SELECT 1'))
    return db

def get_db():
    """
    Get a database session with retry logic for connection failures
    """
    try:
        db = _create_db_session()
        yield db
    except Exception as e:
        logger.error("Error with database session", operation="get_db", error=str(e))
        raise
    finally:
        logger.debug("Closing database session", operation="get_db")
        try:
            db.close()
        except Exception as e:
            logger.warning("Error while closing database session", operation="get_db", error=str(e))
            # We don't raise here as this is in a finally block
