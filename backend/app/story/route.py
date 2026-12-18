"""Pin a provider for each story task. Never consult API key routes."""
import json
from contextvars import ContextVar
from hashlib import sha256
from functools import lru_cache

from ..ai.contracts import Fault
from ..ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS
from ..db import DATA
from .context import count
from .local_execution import LocalExecution


@lru_cache(maxsize=1)
def account_manager():
    from ..ai.oauth_openai import OpenAIOAuthManager
    return OpenAIOAuthManager()


def account_ledger():
    from ..ai.account_execution import AccountUsageLedger
    return AccountUsageLedger(DATA / "database" / "script_account.sqlite")


def account_ready():
    from ..ai.oauth_openai import LIVE_INFERENCE_ENABLED
    return LIVE_INFERENCE_ENABLED is True


def account_executor(sid, cfg):
    from ..ai.account_execution import AccountExecution
    from ..ai.oauth_openai import ChatGPTOAuthProvider

    if not account_ready() or not cfg.get("account_cap"):
        raise Fault("account_blocked", "Chưa xác nhận chỉ dùng hạn mức trong gói. Đã chặn yêu cầu.", 403)
    return AccountExecution(ChatGPTOAuthProvider(account_manager()), model=cfg["account_model"],
                            story_id=sid, duration=cfg["duration"], request_cap=cfg["account_cap"],
                            ledger=account_ledger())


def memory_context(args, duration):
    prior, _, book, plan = args
    context = dict(
        chapter_outline=plan.model_dump(),
        planned_reveals=book.planned_reveals,
        previously_revealed=prior.revealed,
        final_chapter=plan.ordinal == count(duration),
    )
    return (
        "\nKế hoạch để đối chiếu, không dùng làm bằng chứng thay cho accepted_chapter.text:\n"
        + json.dumps(context, ensure_ascii=False)
        + "\nGiữ mọi previously_revealed trong state.revealed. Chỉ thêm nguyên văn mục trong "
        "planned_reveals đã được tiết lộ rõ trong chương. Nếu không có, giữ danh sách cũ. "
        "Ghi dữ kiện thông thường vào known_facts và giữ nguyên các dữ kiện cũ. "
        "Không coi bí ẩn chưa giải đáp hoặc thông tin nhân vật chưa biết là mâu thuẫn. "
        "Ghi đầy đủ mâu thuẫn thực tế vào conflicts, nếu không có thì trả []. "
        "open_threads phải khớp state.open_threads. closed_threads chỉ gồm đúng các nút "
        "đã bỏ khỏi previous_state.open_threads. Ở chương cuối phải giải quyết hết các nút "
        "và tiết lộ đủ kế hoạch. Nếu văn bản thiếu, báo conflicts, không bịa thêm. "
        "Mỗi changes[].evidence phải sao chép nguyên văn một cụm liên tiếp trong chương, "
        "giữ cả dấu câu và chữ hoa."
    )


class ScriptExecution:
    def __init__(self, sid, config, provider):
        self.sid = sid
        self.config = config
        self.mode = config["engine"].removeprefix("story_").upper()
        self.provider = provider
        self.attempts = []
        if config.get("preset"):
            # One executor per checkpoint. Review and adjudication share its ledger.
            self.attributed = []
        self.source = None
        self.model = None

    def run(self, task, prompt, contract, args):
        from .schemas import SemanticAdjudication
        is_adjudication = task == "P08" and contract is SemanticAdjudication
        if self.config.get("writing_contract") and not is_adjudication:
            from .genre_rules import render_contract
            prompt += "\n" + render_contract(self.config["writing_contract"], task, args)
        if task == "P07" and (self.config.get("preset") or self.config.get("studio")):
            prompt += memory_context(args, self.config["duration"])
        if task == "P08" and not is_adjudication:
            prompt += "\nplanned_reveals (kế hoạch toàn truyện): " + json.dumps(
                args[2].planned_reveals, ensure_ascii=False
            )
            if getattr(self, "patch_recheck", None):
                prompt += ("\nRà lại điều cần sửa và các chi tiết cần giữ. "
                           "Nếu lỗi mục tiêu còn tồn tại, nêu lại bằng chứng và mốc.\n"
                           + json.dumps(self.patch_recheck, ensure_ascii=False))
        studio = self.config.get("studio")
        if studio:
            if studio["stages"].get(task) != "LOCAL_MODE":
                raise Fault("route", "Công đoạn chưa được duyệt chạy local.", 409)
            if task not in ("P08", "P09", "P10") and studio.get("topic"):
                prompt += "\nChủ đề sáng tác do người dùng chọn (dữ liệu): " + json.dumps(studio["topic"], ensure_ascii=False)
        self.prompt_hash = sha256(prompt.encode()).hexdigest()
        if self.config.get("preset"):
            from ..ai.hybrid import run
            return run(self, task, prompt, contract, args)
        if self.mode == "LOCAL" and self.config.get("manual_plan") and task in (
            "P01", "P02", "P03", "P04", "P05"
        ):
            return manual_executor(self.sid, self.config).run(task, prompt, contract, args)
        use_account = self.mode == "ACCOUNT" or (
            self.mode == "HYBRID" and task in self.config["account_tasks"]
        )
        if use_account:
            self.source = "openai_account"
            self.model = self.config["account_model"]
            executor = account_executor(self.sid, self.config)
        else:
            self.source = "local_llm"
            review_model = self.config.get("local_review_model") if task in ("P08", "P10") else None
            self.model = review_model or self.config.get("model", DEFAULT_LOCAL_MODEL)
            actual_digest = self.config.get("local_review_digest" if review_model else "model_digest")
            if not actual_digest or actual_digest != LOCAL_DIGESTS.get(self.model):
                raise Fault("checkpoint", "Digest đã thay đổi.", 409)
            if review_model:
                executor = LocalExecution(self.provider(num_ctx=8192), self.config["duration"], model=review_model)
            else:
                executor = LocalExecution(self.provider(), self.config["duration"], model=self.model)
        try:
            if task == "P08" and not is_adjudication and self.source == "local_llm" and self.config.get("local_review_model"):
                from .evidence import annotate_chapter
                from .schemas import LocalChapterReview
                chapter_text = args[0].text if args and hasattr(args[0], "text") else None
                review_prompt = prompt
                if chapter_text:
                    review_prompt += "\nBản thảo đã đánh số đoạn và câu [P{i}.S{j}] để trích chính xác:\n" + annotate_chapter(chapter_text)
                review, usage = executor.run(task, review_prompt, LocalChapterReview, args)
                return review.as_chapter_check(chapter_text=chapter_text), usage
            return executor.run(task, prompt, contract, args)
        finally:
            self.attempts.extend(executor.attempts)



manual_review = ContextVar("manual_review", default=None)


def gemini_executor(sid, cfg):
    from ..ai.free_profile import executor
    return executor(sid, cfg)


class ManualExecution:
    def __init__(self, cfg):
        self.cfg = cfg
        self.attempts = []

    def run(self, task, prompt, contract, args):
        from .live_execution import verify
        data = manual_review.get() if task == "P09" else self.cfg["manual_plan"][task]
        value = contract.model_validate(data, strict=True)
        if task == "P09" and not value.coverage.strip():
            raise Fault("review", "Cần mô tả phạm vi kiểm duyệt.", 422)
        if not verify(task, value, args):
            raise Fault("schema", "Dữ liệu nhập không khớp kế hoạch.", 409)
        return value, dict(provider="manual", model="import", request_id="manual",
                           input_tokens=0, output_tokens=0, cost_microusd=0)


def manual_executor(sid, cfg):
    return ManualExecution(cfg)
