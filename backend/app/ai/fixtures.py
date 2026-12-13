"""Synthetic contract examples only. No quality or story generation claims."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from .contracts import Fault, Reply


class Fixtures:
    def __init__(self):
        self.entries = {}
        for item in json.loads(
            Path(__file__).with_name("fixtures.json").read_text("utf-8")
        ):
            self.register(item["task"], item["schema"], item["output"])

    @staticmethod
    def key(task, schema):
        return (task, json.dumps(schema, sort_keys=True, ensure_ascii=False))

    def register(self, task, schema, output):
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(output)
        self.entries[self.key(task, schema)] = output

    def respond(self, request):
        mode = request.mock_scenario
        if mode == "timeout":
            raise Fault("timeout", "MOCK · Quá thời gian chờ.", 504)
        if mode == "rate_limit":
            raise Fault("http_429", "MOCK · Giới hạn lượt gọi.", 429)
        if mode == "schema_error":
            raise Fault("schema", "MOCK · Đầu ra sai JSON Schema.", 502)
        schema = request.output_schema
        if schema is None:
            text = "MOCK · " + request.task + " · Mô phỏng nội bộ"
        else:
            item = self.entries.get(
                self.key(request.task, schema), {"simulation": True}
            )
            text = json.dumps(item, ensure_ascii=False)
        return Reply(
            text, len(request.prompt.split()), len(text.split()), mode != "incomplete"
        )
