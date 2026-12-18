"""Read Windows performance counters locally, leaving unavailable metrics null."""

import ctypes as c
import os
import time


def gpu():
    try:
        nv = c.WinDLL("nvml.dll", winmode=0x800)  # System32 only
        if nv.nvmlInit_v2():
            return {}
        try:
            handle = c.c_void_p()
            name = c.create_string_buffer(128)
            mem = (c.c_ulonglong * 3)()
            if (
                nv.nvmlDeviceGetHandleByIndex_v2(0, c.byref(handle))
                or nv.nvmlDeviceGetName(handle, name, len(name))
                or nv.nvmlDeviceGetMemoryInfo(handle, mem)
                or not mem[0]
            ):
                return {}
            return dict(
                gpu_available=True,
                gpu_name=name.value.decode(errors="replace"),
                vram_total_mb=mem[0] >> 20,
                vram_used_mb=mem[2] >> 20,
                vram_percent=round(100 * mem[2] / mem[0], 1),
            )
        finally:
            nv.nvmlShutdown()
    except (OSError, AttributeError):
        return {}


def snapshot():
    info = dict(
        cpu_cores=os.cpu_count(),
        cpu_percent=None,
        ram_percent=None,
        ram_used_mb=None,
        ram_total_mb=None,
        gpu_available=False,
        vram_used_mb=None,
        vram_total_mb=None,
        vram_percent=None,
        gpu_slot="chưa xác định",
        updated_at=int(time.time()),
    )
    if os.name == "nt":
        kernel = c.windll.kernel32

        def times():
            idle, system, user = [c.c_ulonglong() for _ in range(3)]
            if kernel.GetSystemTimes(c.byref(idle), c.byref(system), c.byref(user)):
                return idle.value, system.value + user.value
            return 0, 0

        idle, total = times()
        time.sleep(0.1)
        idle2, total2 = times()
        if total2 > total > 0:
            info["cpu_percent"] = round(
                100 * (1 - (idle2 - idle) / (total2 - total)), 1
            )
        # MEMORYSTATUSEX contains two DWORDs followed by seven 64-bit counters.
        mem = (c.c_ulonglong * 8)()
        mem[0] = c.sizeof(mem)
        if kernel.GlobalMemoryStatusEx(mem) and mem[1]:
            info.update(
                ram_total_mb=mem[1] >> 20,
                ram_used_mb=(mem[1] - mem[2]) >> 20,
                ram_percent=round(100 * (1 - mem[2] / mem[1]), 1),
            )
        info.update(gpu())
    from .core.gpu_coordinator import get_gpu_coordinator
    info["gpu_slot"] = get_gpu_coordinator().active_slot or "idle"
    return info
