import json
import random
import re
from collections import Counter
from typing import Literal

from pydantic import Field, field_validator
from ..db import ROOT
from ..ai.contracts import Input, Fault
from ..mock import Batch

LIBRARY = (ROOT / "docs/MASTER_PROMPT_LIBRARY.md").read_text("utf-8")
PARTS = {p.split()[0]: p.strip() for p in LIBRARY.split("\n## ")[1:]}
RULES = {
    line[2:].split(":")[0]: line
    for line in PARTS["GENRE_RULES"].splitlines()
    if line.startswith("- ")
}
TROPES = [
    "Bí mật gia đình",
    "Lời hứa cũ",
    "Thân phận bị giấu",
    "Cuộc đua sinh tồn",
    "Giải mã manh mối",
]
TASKS = tuple(f"P{i:02}" for i in range(1, 14))
TOKEN = re.compile(r"\{\{(\w+)\}\}")


class StoryBatch(Batch):
    engine: Literal["story_mock"] = "story_mock"
    mode: Literal["manual", "semi", "auto"] = "semi"
    trope: str = Field("Tự động", min_length=1, max_length=80)
    seed: int | None = Field(None, ge=0, le=2**31 - 1)


class Entry(Input):
    kind: Literal["genre", "trope"]
    name: str = Field(min_length=1, max_length=80)
    weight: int = Field(ge=0, le=10000)
    locked: bool = False

    @field_validator("name")
    @classmethod
    def clean(cls, name):
        if not name.strip() or name.strip() == "Tự động":
            raise ValueError("Tên không hợp lệ")
        return name.strip()


class Template(Input):
    task: str
    template: str = Field(min_length=10, max_length=12000)
    expected_version: int = Field(ge=1)


def init(q):
    if not q("SELECT 1 FROM catalog LIMIT 1").first():
        for kind, names in (("genre", RULES), ("trope", TROPES)):
            for name in names:
                q("INSERT INTO catalog VALUES(?,?,10,0)", kind, name)
    from .schemas import OUTPUT

    for task in TASKS:
        if task not in PARTS:
            continue
        if not q("SELECT 1 FROM prompts WHERE task=?", task).first():
            q(
                "INSERT INTO prompts(task,version,template,schema_json) VALUES(?,1,?,?)",
                task,
                PARTS["SYSTEM_COMMON"] + "\n" + PARTS[task],
                json.dumps(OUTPUT[task].model_json_schema() if task in OUTPUT else {"type": "object"}),
            )


def settings(q):
    init(q)
    return dict(
        catalog=[dict(r) for r in q("SELECT * FROM catalog ORDER BY kind,name")],
        prompts=[
            dict(r)
            for r in q("""SELECT id,task,version,template FROM prompts
            WHERE task IN ('P01','P02','P03','P04','P05','P06','P07','P08','P09','P10','P11','P12','P13') ORDER BY task,version DESC""")
        ],
    )


def render(template, inputs):
    def replace(match):
        name = match.group(1)
        if name not in inputs:
            raise ValueError("Thiếu biến prompt " + name)
        return json.dumps(inputs[name], ensure_ascii=False)

    return TOKEN.sub(replace, template)


def revise(q, data):
    init(q)
    if data.task not in TASKS:
        raise Fault("task", "Mã prompt không hợp lệ.")
    required = set(TOKEN.findall(PARTS[data.task]))
    if set(TOKEN.findall(data.template)) != required or any(
        x in TOKEN.sub("", data.template) for x in ("{{", "}}")
    ):
        raise Fault("variables", "Phải giữ đúng các biến trong mẫu gốc.")
    row = q(
        "SELECT * FROM prompts WHERE task=? ORDER BY version DESC LIMIT 1", data.task
    ).first()
    if row["version"] != data.expected_version:
        raise Fault("version", "Prompt đã thay đổi. Hãy tải lại.", 409)
    q(
        "INSERT INTO prompts(task,version,template,schema_json) VALUES(?,?,?,?)",
        data.task,
        data.expected_version + 1,
        data.template,
        row["schema_json"],
    )


def select(entries, seed, genre, trope, recent):
    pairs = []
    weights = []
    counts = Counter(recent)

    def allowed(kind, name):
        return [
            e
            for e in entries
            if e["kind"] == kind
            and not e["locked"]
            and e["weight"] > 0
            and name in ("Tự động", e["name"])
        ]

    for g in allowed("genre", genre):
        for t in allowed("trope", trope):
            pair = (g["name"], t["name"])
            if pair[0] == pair[1]:
                continue
            pairs.append(pair)
            weights.append(g["weight"] * t["weight"] / (1 + counts[pair]))
    if not pairs:
        raise Fault("catalog", "Không có tổ hợp đang mở với trọng số dương.", 409)
    rng = random.Random(seed)
    g, t = rng.choices(pairs, weights, k=1)[0]
    return dict(
        genre=g,
        trope=t,
        setting=rng.choice(["Bến Sóng", "Làng Gốm", "Đảo Vân"]),
        pov="Ngôi thứ ba",
        ending=rng.choice(["Đoàn tụ", "Hòa giải"]),
        seed=seed,
        rule=RULES.get(g, "Giữ nguyên luật thế giới đã xác lập."),
    )


def pin(q, batch, n, story, common, writing_contract=None):
    recent = [
        (r["g"], r["t"])
        for r in q("""SELECT json_extract(genre_json,'$.genre') g,
        json_extract(genre_json,'$.trope') t FROM stories WHERE json_type(genre_json)='object'
        ORDER BY rowid DESC LIMIT 20""")
    ]
    seed = (
        batch.seed if batch.seed is not None else random.SystemRandom().randrange(2**31)
    ) + n
    if writing_contract:
        genre = writing_contract["genres"][0]
        tropes = writing_contract["tropes"]
        for entry in common["catalog"]:
            names = writing_contract["genres"] if entry["kind"] == "genre" else tropes
            if entry["name"] in names and (entry["locked"] or entry["weight"] <= 0):
                raise Fault("catalog", "Tổ hợp có mục đã khóa.", 409)
        choice = dict(genre=genre, trope=", ".join(tropes), seed=seed,
                      setting="Theo hồ sơ truyện", pov="Theo hồ sơ truyện",
                      ending="Theo dàn ý", rule=RULES.get(genre, "Theo hợp đồng sáng tác"))
    else:
        choice = select(common["catalog"], seed, batch.genre, batch.trope, recent)
    q(
        "UPDATE stories SET genre_json=? WHERE id=?",
        json.dumps(choice, ensure_ascii=False),
        story,
    )
    for p in common["prompts"]:
        q(
            "INSERT OR IGNORE INTO story_prompts VALUES(?,?,?)",
            story,
            p["task"],
            p["id"],
        )
    return json.dumps(
        dict(
            batch.model_dump(mode="json"),
            selection=choice,
            weights=common["catalog"],
            recent=recent,
            genre=choice["genre"],
            trope=choice["trope"],
            seed=seed,
        ),
        ensure_ascii=False,
    )


def history(q, story):
    return {
        r["task"]: dict(r)
        for r in q(
            """SELECT p.task,p.version,p.template FROM prompts p
        JOIN story_prompts s ON s.prompt_id=p.id WHERE s.story_id=? ORDER BY p.task""",
            story,
        )
    }
