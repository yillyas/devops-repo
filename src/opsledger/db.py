"""
Database engine, session factory, and readiness check for OpsLedger.
Builds the MySQL connection URL from environment settings and configures SQLAlchemy
pooling (pool_size, max_overflow, pool_recycle, pool_pre_ping, pool_timeout).
Provides get_db dependencies and a bounded SELECT 1 check for /readyz.
"""

import os
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

DB_HOST = os.getenv("DB_HOST", "mysql.database-dev.svc.cluster.local")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "opsledger_dev")
DB_USER = os.getenv("DB_USER", "opsledger_app")
DB_PASSWORD = quote_plus(os.getenv("DB_PASSWORD", ""))

DATABASE_URL = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"

engine = create_engine(
    DATABASE_URL,
    pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")),
    pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "1800")),
    pool_pre_ping=os.getenv("DB_POOL_PRE_PING", "true").lower() == "true",
    pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "30")),
    connect_args={"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "3"))},
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_ready(timeout_seconds: float = 2.0) -> tuple[bool, str]:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SET SESSION MAX_EXECUTION_TIME = 2000")
            conn.execute(text("SELECT 1"))
        return True, "ok"
    except Exception as exc:
        return False, str(exc)