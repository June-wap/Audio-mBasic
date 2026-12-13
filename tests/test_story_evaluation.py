"""Only synthetic metadata and briefs. No model calls or generated stories."""

from copy import deepcopy
import json
import pytest
from story_evaluation import PLOT, prepare, score


def labelled():
    packet = prepare()
    for key, row in packet["stories"].items():
        tag = key.replace("C", "A")
        row.update(
            rights_confirmed=True,
            text=row["brief"],
            features={name: tag + "-" + name for name in PLOT},
        )
    for row in packet["pairs"]:
        label = "duplicate" if row["right"].endswith("C") else "distinct"
        row.update(reader1=label, reader2=label)
    return packet


def test_packet_is_not_evaluation():
    packet = prepare()
    assert len(packet["stories"]) == 15 and len(packet["pairs"]) == 15
    assert len({s["genre"] for s in packet["stories"].values()}) == 5
    with pytest.raises(ValueError):
        score(packet)


def test_reader_disagreement_and_controls():
    packet = labelled()
    packet["pairs"][0]["reader2"] = "duplicate"
    with pytest.raises(ValueError):
        score(packet)
    packet["pairs"][0]["adjudication"] = "distinct"
    old = deepcopy(packet)
    result = score(packet)
    assert packet == old
    assert len(result["controls"]) == 10
    assert all(m["decision"] == "reject" for m in result["controls"])
    assert sum(result["counts"].values()) == 15
    assert result["counts"] == dict(TP=5, TN=10, FP=0, FN=0)
    assert packet["stories"]["1A"]["text"] not in json.dumps(result, ensure_ascii=False)


def test_require_distinct_inputs():
    packet = labelled()
    packet["stories"]["1C"]["text"] = packet["stories"]["1A"]["text"].upper()
    with pytest.raises(ValueError):
        score(packet)
