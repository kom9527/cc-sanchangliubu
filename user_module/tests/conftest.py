"""
Pytest fixtures — 测试数据库和会话
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from models.base import Base
from models.user import User  # noqa: F401
from models.memo import Memo  # noqa: F401
from models.export_token import ExportToken  # noqa: F401
from models.export_request import ExportRequest  # noqa: F401
from models.audit_log import AuditLog  # noqa: F401
from models.tag import Tag, MemoTag  # noqa: F401


@pytest.fixture(scope="function")
def engine():
    """创建内存数据库引擎（每次测试独立）"""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    from sqlalchemy import event
    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_connection, connection_record):
        import sqlite3
        if isinstance(dbapi_connection, sqlite3.Connection):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)


@pytest.fixture(scope="function")
def db(engine):
    """创建独立数据库会话 (legacy name)"""
    session = Session(engine)
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="function")
def db_session(engine):
    """创建独立数据库会话 (new name for tag tests)"""
    session = Session(engine)
    yield session
    session.rollback()
    session.close()
