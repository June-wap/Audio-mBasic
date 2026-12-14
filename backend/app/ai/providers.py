import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from .contracts import Fault, Reply, Request
from .fixtures import Fixtures


def retry_delay(value):
    if value.isdigit():
        return int(value[:9])
    try:
        return max(
            0,
            (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds(),
        )
    except (TypeError, ValueError, OverflowError):
        return 0


class BaseLLMProvider(ABC):
    @abstractmethod
    def models(self) -> list[str]: ...

    @abstractmethod
    def generate(self, name: str, request: Request) -> Reply: ...


class MockProvider(BaseLLMProvider):
    def __init__(self, fixtures=None):
        self.fixtures = fixtures or Fixtures()

    def models(self):
        return []

    def generate(self, name, request):
        return self.fixtures.respond(request)


class Remote(BaseLLMProvider):
    def __init__(self, key, timeout, transport=None):
        self.key, self.timeout, self.transport = key, timeout, transport

    def send(self, path, body=None, params=None):
        try:
            with httpx.Client(
                timeout=self.timeout,
                trust_env=False,
                follow_redirects=False,
                transport=self.transport,
                headers=self.headers(),
            ) as client:
                res = client.request(
                    "POST" if body else "GET", self.url + path, json=body, params=params
                )
        except httpx.TimeoutException:
            raise Fault(
                "timeout", "Quá thời gian chờ. Cần đối soát chi phí.", 504
            ) from None
        except httpx.HTTPError:
            raise Fault(
                "network", "Không thể xác nhận kết quả từ nhà cung cấp.", 502
            ) from None
        if not res.is_success:
            status = res.status_code
            if status == 429:
                try:
                    detail = res.json()["error"]
                    if (
                        detail.get("code") == "insufficient_quota"
                        or detail.get("type") == "insufficient_quota"
                    ):
                        raise Fault("quota", "Tài khoản không còn hạn mức.", 409)
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
            raise Fault(
                f"http_{status}",
                f"Nhà cung cấp trả lỗi HTTP {status}.",
                502,
                retry_delay(res.headers.get("retry-after", "")),
            )
        try:
            if self.key in res.text:
                raise ValueError
            data = res.json()
            if not isinstance(data, dict) or self.key in json.dumps(
                data, ensure_ascii=False
            ):
                raise ValueError
            return data
        except (ValueError, UnicodeError):
            raise Fault("invalid_response", "Phản hồi không hợp lệ.", 502) from None


class OpenAIProvider(Remote):
    url = "https://api.openai.com/v1"

    def headers(self):
        return {"Authorization": "Bearer " + self.key}

    def models(self):
        return [m["id"] for m in self.send("/models")["data"]]

    def generate(self, name, request):
        body = {
            "model": name,
            "input": request.prompt,
            "store": False,
            "max_output_tokens": request.max_tokens,
        }
        if request.output_schema is not None:
            body["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": "asf_output",
                    "schema": request.output_schema,
                    "strict": True,
                }
            }
        data = self.send("/responses", body)
        usage = data["usage"]
        text = "".join(
            c["text"]
            for item in data.get("output", [])
            if item["type"] == "message"
            for c in item["content"]
            if c["type"] == "output_text"
        )
        if self.key in text:
            raise Fault("invalid_response", "Phản hồi không hợp lệ.", 502)
        return Reply(
            text,
            usage["input_tokens"],
            usage["output_tokens"],
            data.get("status") == "completed",
        )


class GeminiProvider(Remote):
    max_pages = 10
    url = "https://generativelanguage.googleapis.com/v1beta"

    def headers(self):
        return {"x-goog-api-key": self.key}

    def models(self):
        names, seen = set(), set()
        params = {"pageSize": 1000}
        for _ in range(self.max_pages):
            page = self.send("/models", params=params)
            for model in page.get("models", []):
                if "generateContent" in model.get("supportedGenerationMethods", []):
                    names.add(model["name"].removeprefix("models/"))
            token = page.get("nextPageToken")
            if token is None or token == "":
                return sorted(names)
            if not isinstance(token, str) or token in seen or len(token) > 4096:
                raise Fault(
                    "pagination", "Gemini trả mã trang bị lặp hoặc không hợp lệ.", 502
                )
            seen.add(token)
            params["pageToken"] = token
        raise Fault("page_limit", "Danh sách Gemini vượt giới hạn 10 trang.", 502)

    def generate(self, name, request):
        config = {"maxOutputTokens": request.max_tokens}
        if request.output_schema is not None:
            config.update(
                responseMimeType="application/json",
                responseJsonSchema=request.output_schema,
            )
        data = self.send(
            f"/models/{name}:generateContent",
            {
                "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
                "generationConfig": config,
            },
        )
        usage = data["usageMetadata"]
        inputs = usage["promptTokenCount"]
        outputs = usage["totalTokenCount"] - inputs
        candidate = (data.get("candidates") or [{}])[0]
        text = "".join(
            p.get("text", "")
            for p in candidate.get("content", {}).get("parts", [])
            if not p.get("thought")
        )
        if self.key in text:
            raise Fault("invalid_response", "Phản hồi không hợp lệ.", 502)
        return Reply(text, inputs, outputs, candidate.get("finishReason") == "STOP")


PROVIDERS = {"mock": MockProvider, "openai": OpenAIProvider, "gemini": GeminiProvider}
BAD_DATA = (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError)


def discover(adapter):
    try:
        return sorted(
            {
                n
                for n in adapter.models()
                if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,119}", n)
            }
        )
    except BAD_DATA:
        raise Fault("invalid_response", "Danh sách model không hợp lệ.", 502) from None
