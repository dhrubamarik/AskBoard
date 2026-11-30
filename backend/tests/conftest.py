import os
import shutil
import tempfile
from pathlib import Path

_TEST_DIR = tempfile.mkdtemp(prefix="askboard-phase1-")
os.environ["SECRET_KEY"] = "phase-one-test-secret-key"
os.environ["ENVIRONMENT"] = "development"
os.environ["DATA_DIR"] = _TEST_DIR
os.environ["DATABASE_URL"] = f"sqlite:///{(Path(_TEST_DIR) / 'test.db').as_posix()}"

import pytest
from fastapi.testclient import TestClient
from app.core import rate_limit
from app.database import Base, engine
from app.main import app

@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limit.reset_auth_rate_limits()
    with TestClient(app) as test_client:
        yield test_client
    rate_limit.reset_auth_rate_limits()
    Base.metadata.drop_all(bind=engine)

def teardown_module():
    shutil.rmtree(_TEST_DIR, ignore_errors=True)