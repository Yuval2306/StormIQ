import os
import tempfile
from pathlib import Path

os.environ["STORMIQ_ENV_FILE"] = ""  # never read backend/.env (real keys) in tests
os.environ.setdefault("ENVIRONMENT", "development")
_DB = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_DB}"
os.environ["AGENT_DEV_MODEL"] = "false"  # tests never use the scripted dev model unless they opt in

import pytest


@pytest.fixture(scope="session", autouse=True)
def _database():
    from app import models  # noqa: F401
    from app.db import Base, get_engine, session_scope
    from app.seed import seed_hubs, seed_strategic_inputs

    Base.metadata.create_all(get_engine())
    with session_scope() as s:
        seed_hubs(s)
        s.flush()
        seed_strategic_inputs(s)
    yield
