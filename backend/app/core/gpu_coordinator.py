"""PoC 2C — GPU / VRAM Mutual Exclusion Coordinator for RTX 4050 6 GB (LLM <-> Local F5-TTS).

Ensures Local LLM (Ollama) and Local GPU TTS (F5-TTS) never contend for limited 6 GB VRAM
simultaneously. When switching from `llm_local` to `tts_f5`, invokes registered unload hooks
(e.g., Ollama `keep_alive: 0`) before granting the GPU slot.
"""

from __future__ import annotations

from contextlib import contextmanager
from threading import Lock
from pathlib import Path
import sys
import time
from typing import Callable, Iterator, Literal

GPUSlot = Literal["llm_local", "tts_f5"]


class GPUBusyError(RuntimeError):
    """Raised when GPU slot is already held by another workload and non-blocking acquire is requested."""


class GPUCoordinator:
    """Thread-safe exclusive GPU slot manager with automatic VRAM handoff hooks."""

    def __init__(self, lease_path: Path | None = None) -> None:
        self.lease_path = lease_path.resolve() if lease_path else None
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
    def _lease(self, deadline, blocking):
        if self.lease_path is None:
            yield None
            return
        self.lease_path.parent.mkdir(parents=True, exist_ok=True)
        # Byte zero is the OS lock. Byte one records the resident owner across
        # worker exits. Closing the handle releases the lock even after a crash.
        self.lease_path.touch(exist_ok=True)
        with self.lease_path.open("r+b", buffering=0) as handle:
            while True:
                try:
                    if sys.platform == "win32":
                        import msvcrt
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except (PermissionError, BlockingIOError):
                    if not blocking or time.monotonic() >= deadline:
                        raise GPUBusyError("GPU đang được tiến trình khác sử dụng.") from None
                    time.sleep(min(0.05, max(0, deadline - time.monotonic())))
            handle.seek(1)
            yield handle

    @contextmanager
    def acquire(self, slot: GPUSlot, *, blocking: bool = True, timeout: float = 30.0) -> Iterator[GPUSlot]:
        markers = {"llm_local": b"L", "tts_f5": b"T"}
        deadline = time.monotonic() + timeout
        if not self._lock.acquire(blocking=blocking, timeout=timeout if blocking else -1):
            raise GPUBusyError("GPU đang bận.")
        try:
            with self._lease(deadline, blocking) as handle:
                previous = self._last_slot
                if handle is not None:
                    marker = handle.read()
                    if marker and marker not in markers.values():
                        raise GPUBusyError("Không xác minh được chủ GPU.")
                    previous = next((k for k, v in markers.items() if v == marker), None)
                if previous and previous != slot:
                    hook = self._unload_hooks.get(previous)
                    if hook is None and handle is not None:
                        raise GPUBusyError("Thiếu cơ chế thu hồi GPU của tiến trình trước.")
                    if hook is not None:
                        hook()
                if handle is not None:
                    handle.seek(1)
                    handle.write(markers[slot])
                self._last_slot = self._active_slot = slot
                yield slot
        finally:
            self._active_slot = None
            self._lock.release()
