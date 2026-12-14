"""Cross-process refresh worker used by tests/test_account_hardening.py (not a test module).

Each process shares a file-backed vault and a counter file standing in for the OpenAI token
endpoint. With the cross-process lock + double-checked reload, exactly one process refreshes.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.ai.oauth_openai import OPENAI_SIWC_SCOPE, OPENAI_TOKEN_URL, OpenAIOAuthManager  # noqa: E402


class FileVault:
    def __init__(self, path: Path) -> None:
        self.path = path

    def _read(self) -> dict:
        for _ in range(200):
            try:
                return json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}
            except (PermissionError, json.JSONDecodeError):
                time.sleep(0.01)
        raise RuntimeError("vault read failed")

    def _write(self, data: dict) -> None:
        tmp = self.path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data), "utf-8")
        for _ in range(200):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.01)
        raise RuntimeError("vault write failed")

    def put(self, key: str, value: str) -> None:
        data = self._read()
        data[key] = value
        self._write(data)

    def get(self, key: str) -> str:
        data = self._read()
        if key not in data:
            raise KeyError(key)
        return data[key]

    def delete(self, key: str) -> None:
        data = self._read()
        data.pop(key, None)
        self._write(data)


def main() -> None:
    vault_path, lock_path, counter_path, start_at = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])

    def handler(req: httpx.Request) -> httpx.Response:
        if str(req.url) == OPENAI_TOKEN_URL:
            body = parse_qs(req.content.decode())
            assert body["grant_type"] == ["refresh_token"]
            with open(counter_path, "a", encoding="utf-8") as fh:
                fh.write(f"{os.getpid()}\n")
            time.sleep(0.3)
            return httpx.Response(
                200,
                json={
                    "access_token": "tok-xproc-fresh",
                    "refresh_token": "ref-xproc-2",
                    "expires_in": 3600,
                    "scope": OPENAI_SIWC_SCOPE,
                },
            )
        return httpx.Response(404)

    oauth = OpenAIOAuthManager(
        vault=FileVault(Path(vault_path)),
        transport=httpx.MockTransport(handler),
        lock_path=Path(lock_path),
    )
    while time.time() < start_at:
        time.sleep(0.005)
    assert oauth.get_valid_access_token(require_usage_scope=True) == "tok-xproc-fresh"


if __name__ == "__main__":
    main()
