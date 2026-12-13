from typing import Protocol
from ..ai.gateway import Gateway
from . import simulation


class Execution(Protocol):
    mode: str

    def run(self, task: str, prompt: str, contract: type, args: tuple) -> tuple: ...


class MockExecution:
    mode = "MOCK"
    fixtures = dict(
        P01=simulation.ideas,
        P02=simulation.rank,
        P03=simulation.bible,
        P04=simulation.outline,
        P05=simulation.hooks,
        P06=simulation.write,
        P07=simulation.remember,
        P08=simulation.inspect_chapter,
    )

    def run(self, task, prompt, contract, args):
        fixture = self.fixtures[task](*args)
        result, usage = Gateway.story_mock(task, prompt, contract, fixture)
        return result, dict(usage, provider="mock", model="fixture")
