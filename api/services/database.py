import os
from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

# Get the database URL from environment variables
DATABASE_URL = os.environ.get("DATABASE_URL", None)

if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable not set")

# Convert MySQL URL to SQLAlchemy format if needed
if DATABASE_URL.startswith("mysql://"):
    # Replace mysql:// with mysql+pymysql:// for SQLAlchemy
    DATABASE_URL = DATABASE_URL.replace("mysql://", "mysql+pymysql://", 1)

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    """
    Get a database session
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()