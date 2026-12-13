"""Import build_approved_mock from isolated pytest runs with the project's conftest."""

from uuid import uuid4
from backend.app.story import api, quality, catalog, storage
from backend.app.story.binding import approved_binding
from backend.app.db import transaction
from backend.app import worker


def build_approved_mock():
    batch = api.create(catalog.StoryBatch(duration=30, seed=727), uuid4().hex)
    sid = batch["story_ids"][0]
    for _ in range(36):
        assert worker.tick()
    assert quality.run(sid, 1)["stage"] == "READY"
    api.approve(sid, api.Approval(script_version=1))
    with transaction() as q:
        binding = approved_binding(q, sid, 1, mode="MOCK")
        script = storage.get_story(q, sid)
    return dict(
        mode="MOCK",
        simulation=True,
        script_binding=binding,
        chapters=script["chapters"],
    )
