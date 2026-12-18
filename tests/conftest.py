import os
import tempfile

import pytest
from alembic import command
from alembic.config import Config

temp = tempfile.TemporaryDirectory()
os.environ["ASF_DATA"] = temp.name


@pytest.fixture(scope="session", autouse=True)
def migrate():
    from backend.app.db import engine

    command.upgrade(Config("alembic.ini"), "head")
    yield
    engine.dispose()
    temp.cleanup()


@pytest.fixture(autouse=True)
def clean(migrate):
    import shutil
    from backend.app.db import DATA, engine

    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE stories SET approved_script_id=NULL")
        for table in (
            "script_queue",
            "account_sessions",
            "tts_usage",
            "audio_exports",
            "audio_chunks",
            "audio_runs",
            "voice_profiles",
            "rewrites",
            "quality_reports",
            "quality_runs",
            "script_versions",
            "chapters",
            "story_prompts",
            "prompts",
            "catalog",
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
    auto_dir = DATA / "automation"
    if auto_dir.exists():
        shutil.rmtree(auto_dir, ignore_errors=True)
    import backend.app.api as _api_mod

    from backend.app.core import gpu_coordinator
    gpu_coordinator._default_gpu_coordinator = None
    _api_mod._scheduler_runtime = None
