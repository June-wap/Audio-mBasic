import os
import tempfile

import pytest
from alembic import command
from alembic.config import Config

temp = tempfile.TemporaryDirectory()
os.environ["ASF_DATA"] = temp.name
from backend.app.db import engine


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()
    temp.cleanup()


@pytest.fixture(autouse=True)
def clean(migrate):
    with engine.begin() as conn:
        for table in (
            "usage",
            "routes",
            "models",
            "providers",
            "events",
            "steps",
            "artifacts",
            "jobs",
            "stories",
            "batches",
        ):
            conn.exec_driver_sql("DELETE FROM " + table)
