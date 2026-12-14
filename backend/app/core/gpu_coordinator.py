"""PoC 2C — GPU / VRAM Mutual Exclusion Coordinator for RTX 4050 6 GB (LLM <-> Local F5-TTS).

Ensures Local LLM (Ollama) and Local GPU TTS (F5-TTS) never contend for limited 6 GB VRAM
simultaneously. When switching from `llm_local` to `tts_f5`, invokes registered unload hooks
(e.g., Ollama `keep_alive: 0`) before granting the GPU slot.
"""

from __future__ import annotations

from contextlib import contextmanager
from threading import Lock
from typing import Callable, Iterator, Literal

GPUSlot = Literal["llm_local", "tts_f5"]


class GPUBusyError(RuntimeError):
    """Raised when GPU slot is already held by another workload and non-blocking acquire is requested."""


class GPUCoordinator:
    """Thread-safe exclusive GPU slot manager with automatic VRAM handoff hooks."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._active_slot: GPUSlot | None = None
        self._last_slot: GPUSlot | None = None
        self._unload_hooks: dict[GPUSlot, Callable[[], None]] = {}

    def register_unload_hook(self, slot: GPUSlot, hook: Callable[[], None]) -> None:
        self._unload_hooks[slot] = hook

    @property
    def active_slot(self) -> GPUSlot | None:
        return self._active_slot

    @contextmanager
    def acquire(self, slot: GPUSlot, *, blocking: bool = True, timeout: float = 30.0) -> Iterator[GPUSlot]:
        acquired = self._lock.acquire(blocking=blocking, timeout=timeout if blocking else -1)
        if not acquired:
            raise GPUBusyError(f"GPU đang bận bởi slot '{self._active_slot}', không thể cấp cho '{slot}'.")
        try:
            if self._last_slot is not None and self._last_slot != slot:
                hook = self._unload_hooks.get(self._last_slot)
                if hook is not None:
                    hook()
            self._active_slot = slot
            yield slot
        finally:
            self._last_slot = slot
            self._active_slot = None
            self._lock.release()
