"""Start the local supervisor without leaving a console on the desktop."""
import ctypes
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    try:
        subprocess.run(
            [str(Path(sys.executable).with_name("python.exe")), "manage.py", "start"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        ctypes.windll.user32.MessageBoxW(
            0,
            "Không thể chạy Xưởng Local. Kiểm tra ứng dụng đang mở hoặc dùng START.bat để xem lỗi.",
            "AI Story Factory",
            16,
        )


if __name__ == "__main__":
    main()
