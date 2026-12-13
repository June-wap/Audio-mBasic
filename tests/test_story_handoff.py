import pytest
from story_audio_fixture import build_approved_mock
from backend.app.story.binding import approved_binding
from backend.app.ai.contracts import Fault
from backend.app.db import transaction
from backend.app.story import quality, storage, catalog, api
from backend.app import worker
from uuid import uuid4


def test_fixture_mode_and_binding():
    sample = build_approved_mock()
    expected = sample["script_binding"]
    sid = expected["story_id"]
    with transaction() as q:
        assert approved_binding(q, sid, 1, mode="MOCK", expected=expected) == expected
        with pytest.raises(Fault) as err:
            approved_binding(q, sid, 1, mode="LIVE")
        assert err.value.code == "mode_mismatch"
        with pytest.raises(Fault):
            approved_binding(
                q, sid, 1, mode="MOCK", expected=dict(expected, script_sha256="0" * 64)
            )


@pytest.mark.parametrize(
    "genre,scenario",
    [
        ("Trọng sinh", "pass"),
        ("Xuyên không", "pass"),
        ("Xuyên sách", "pass"),
        ("Linh dị/quy tắc", "world"),
        ("Tu tiên", "timeline"),
        ("Hệ thống", "character"),
        ("Thiên kim thật giả", "length"),
        ("Mạt thế", "thread"),
        ("Trọng sinh", "duplicate"),
        ("Xuyên sách", "duplicate"),
    ],
)
def test_evaluation(genre, scenario):
    def create():
        sid = api.create(
            catalog.StoryBatch(
                duration=30, seed=601 + list(catalog.RULES).index(genre), genre=genre
            ),
            uuid4().hex,
        )["story_ids"][0]
        for _ in range(36):
            assert worker.tick()
        return sid

    sid = create()
    version = 1
    if scenario == "duplicate":
        create()
    elif scenario != "pass":
        with transaction(True) as q:
            story = storage.get_story(q, sid)
            chapter = story["chapters"][-1]
            text = chapter["text"]
            updated = dict(
                world=text + " Cửa kho mở khi nước lên.",
                timeline=text + " Ngày 2, trời tối.",
                character=text + " Minh Anh đến.",
                length="Thiếu đoạn kết.",
                thread=text.replace(story["bible"]["planned_reveals"][0], "bí mật"),
            )[scenario]
            version = storage.edit(q, chapter["id"], updated, 1)
    result = quality.run(sid, version)
    assert (result["stage"] == "READY") == (scenario == "pass")
    if scenario != "pass":
        assert ("similarity" if scenario == "duplicate" else scenario) in {
            x["type"] for x in result["report"]["issues"]
        }
