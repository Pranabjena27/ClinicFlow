"""
Pytest Configuration & Fixtures
"""

import os
import sys
from pathlib import Path

# Ensure backend root is in Python module search path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# Isolate Pytest execution from the local development database (backend/clinicflow.db)
_pytest_db_path = (Path(__file__).resolve().parent / "clinicflow_pytest.db").resolve()
if "DATABASE_URL" not in os.environ:
    os.environ["DATABASE_URL"] = f"sqlite:///{_pytest_db_path.as_posix()}"

import pytest
from app.database.base import Base
from app.database.session import engine, SessionLocal
from app.database.seed import seed_database
import app.models  # Ensure all models are registered


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Create schema and baseline synthetic seed data inside isolated pytest DB."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    try:
        seed_database(session)
    finally:
        session.close()
    yield


@pytest.fixture
def db_session():
    """Yield a database session for a test, automatically closing it afterwards."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
