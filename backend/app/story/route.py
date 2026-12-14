"""Pin a provider for each story task. Never consult API key routes."""
from functools import lru_cache

from ..ai.contracts import Fault
from ..ai.local_llm import DEFAULT_LOCAL_MODEL, LOCAL_DIGESTS
from ..db import DATA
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


class ScriptExecution:
    def __init__(self, sid, config, provider):
        self.sid = sid
        self.config = config
        self.mode = config["engine"].removeprefix("story_").upper()
        self.provider = provider
        self.attempts = []
        self.source = None
        self.model = None

    def run(self, task, prompt, contract, args):
        use_account = self.mode == "ACCOUNT" or (
            self.mode == "HYBRID" and task in self.config["account_tasks"]
        )
        if use_account:
            self.source = "openai_account"
            self.model = self.config["account_model"]
            executor = account_executor(self.sid, self.config)
        else:
            self.source = "local_llm"
            self.model = DEFAULT_LOCAL_MODEL
            if self.config.get("model_digest") != LOCAL_DIGESTS[self.model]:
                raise Fault("checkpoint", "Digest đã thay đổi.", 409)
            executor = LocalExecution(self.provider(), self.config["duration"])
        try:
            return executor.run(task, prompt, contract, args)
        finally:
            self.attempts.extend(executor.attempts)

