"""
Database engine, session factory, and readiness check for OpsLedger.
Builds the MySQL connection URL from environment settings and configures SQLAlchemy
pooling (pool_size, max_overflow, pool_recycle, pool_pre_ping, pool_timeout).
Provides get_db dependencies and a bounded SELECT 1 check for /readyz.

Behavior & Fix:
- Behavior: Previously, check_db_ready() reused the shared `engine` QueuePool and
  ignored `timeout_seconds` for pool checkout, so 400-VU spikes could stall
  `/readyz` past Kubernetes' 3s probe timeout and evict pods from Endpoints.
- Fix: Isolate `/readyz` onto a dedicated `NullPool` engine (`_ready_engine`) with
  short connect/read/write timeouts, compute `MAX_EXECUTION_TIME` from a monotonic
  deadline, and coalesce rapid probes with a short TTL cache (`READY_DB_CACHE_TTL_S`).
"""

import os
import threading
import time
from urllib.parse import quote_plus
from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.pool import NullPool

DB_HOST = os.getenv("DB_HOST", "mysql.database-dev.svc.cluster.local")
DB_PORT = int(os.getenv("DB_PORT", "3306"))
DB_NAME = os.getenv("DB_NAME", "opsledger_dev")
DB_USER = os.getenv("DB_USER", "opsledger_app")
DB_PASSWORD = quote_plus(os.getenv("DB_PASSWORD", ""))

DATABASE_URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    "?charset=utf8mb4"
)

engine = create_engine(
    DATABASE_URL,
    pool_size=int(os.getenv("DB_POOL_SIZE", "5")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "5")),
    pool_recycle=int(os.getenv("DB_POOL_RECYCLE", "1800")),
    pool_pre_ping=os.getenv("DB_POOL_PRE_PING", "true").lower() == "true",
    pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "30")),
    connect_args={"connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "3"))},
)

_READY_CONNECT_TIMEOUT = int(os.getenv("READY_DB_CONNECT_TIMEOUT", "1"))
_READY_IO_TIMEOUT = int(os.getenv("READY_DB_IO_TIMEOUT", "1"))
_READY_CACHE_TTL_S = float(os.getenv("READY_DB_CACHE_TTL_S", "1.0"))

_ready_engine = create_engine(
    DATABASE_URL,
    poolclass=NullPool,
    pool_pre_ping=False,
    connect_args={
        "connect_timeout": _READY_CONNECT_TIMEOUT,
        "read_timeout": _READY_IO_TIMEOUT,
        "write_timeout": _READY_IO_TIMEOUT,
    },
)

_ready_lock = threading.Lock()
_ready_cache: tuple[float, bool, str] | None = None

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_ready(timeout_seconds: float = 2.0) -> tuple[bool, str]:
    global _ready_cache

    now = time.monotonic()
    if _READY_CACHE_TTL_S > 0:
        with _ready_lock:
            if _ready_cache is not None:
                cached_at, cached_ok, cached_detail = _ready_cache
                if now - cached_at < _READY_CACHE_TTL_S:
                    return cached_ok, cached_detail

    deadline = now + max(0.2, timeout_seconds)
    try:
        with _ready_engine.connect() as conn:
            remaining_ms = max(100, int((deadline - time.monotonic()) * 1000))
            conn.exec_driver_sql(f"SET SESSION MAX_EXECUTION_TIME = {remaining_ms}")
            conn.execute(text("SELECT 1"))
        ok, detail = True, "ok"
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"

    if _READY_CACHE_TTL_S > 0:
        with _ready_lock:
            _ready_cache = (time.monotonic(), ok, detail)

    return ok, detail