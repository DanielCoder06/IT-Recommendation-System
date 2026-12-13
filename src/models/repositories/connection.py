"""Connection pool PostgreSQL + pgvector."""

import logging
from contextlib import contextmanager
from threading import Lock
from typing import Generator

from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from pgvector.psycopg2 import register_vector

from src.config import settings
from src.models.repositories.schema import apply_schema

logger = logging.getLogger(__name__)

_pool: pool.ThreadedConnectionPool | None = None

_schema_initialized = False
_schema_lock = Lock()


def _get_connection_params() -> dict:
    """Tạo tham số kết nối PostgreSQL."""

    dsn = (settings.DATABASE_URL or "").strip()

    if dsn:
        return {"dsn": dsn}

    return {
        "host": settings.POSTGRES_HOST,
        "port": settings.POSTGRES_PORT,
        "dbname": settings.POSTGRES_DB,
        "user": settings.POSTGRES_USER,
        "password": settings.POSTGRES_PASSWORD,
    }


def get_pool() -> pool.ThreadedConnectionPool:
    """Lấy hoặc khởi tạo PostgreSQL connection pool."""

    global _pool

    if _pool is None:
        _pool = pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=20,
            **_get_connection_params(),
            cursor_factory=RealDictCursor,
        )

        logger.info(
            "Đã tạo ThreadedConnectionPool PostgreSQL (%s)",
            settings.POSTGRES_DB,
        )

    return _pool


def init_database() -> None:
    """
    Khởi tạo schema đúng một lần trong vòng đời process.

    Schema được tạo trước khi ứng dụng nhận request.
    """

    global _schema_initialized

    with _schema_lock:
        if _schema_initialized:
            return

        p = get_pool()
        conn = p.getconn()

        try:
            conn.autocommit = False

            apply_schema(conn)
            conn.commit()

            # Đăng ký kiểu dữ liệu pgvector sau khi extension tồn tại.
            register_vector(conn)

            _schema_initialized = True

            logger.info(
                "Schema đã sẵn sàng cho database %s",
                settings.POSTGRES_DB,
            )

        except Exception:
            conn.rollback()
            logger.exception("Không thể khởi tạo PostgreSQL schema")
            raise

        finally:
            p.putconn(conn)


def get_connection():
    """
    Lấy một connection từ pool.

    Yêu cầu init_database() đã được gọi trước đó.
    """

    if not _schema_initialized:
        raise RuntimeError(
            "Database chưa được khởi tạo. "
            "Hãy gọi init_database() trước."
        )

    p = get_pool()
    conn = p.getconn()

    try:
        conn.autocommit = False
        register_vector(conn)
        return conn

    except Exception:
        p.putconn(conn, close=True)
        raise


def release_connection(conn) -> None:
    """Trả connection về pool."""

    if _pool is not None and conn is not None:
        _pool.putconn(conn)


@contextmanager
def get_db_context() -> Generator:
    """
    Quản lý transaction.

    - Thành công: commit.
    - Lỗi: rollback.
    - Luôn trả connection về pool.
    """

    conn = get_connection()

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        release_connection(conn)