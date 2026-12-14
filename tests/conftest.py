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
    import shutil
    from backend.app.db import DATA

    with engine.begin() as conn:
        conn.exec_driver_sql("UPDATE stories SET approved_script_id=NULL")
        for table in (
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
    import backend.app.core.gpu_coordinator as _gpu_mod

    _api_mod._scheduler_runtime = None
    _gpu_mod._default_gpu_coordinator = None


@pytest.fixture(scope="session")
def legacy_ui():
    """Build the archived UI only for V1.1 browser regression tests."""
    import subprocess
    from pathlib import Path
    subprocess.run(["node", "node_modules/vite/bin/vite.js", "build", "--config", "legacy.config.ts"],
                   cwd="frontend", check=True)
    root = Path("frontend/.legacy/dist")
    (root / "legacy.html").replace(root / "index.html")
