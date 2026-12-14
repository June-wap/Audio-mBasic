"""V1.1 regression fixture, intentionally separate from the production launcher."""
import os
import sys
from pathlib import Path

if "PYTEST_CURRENT_TEST" not in os.environ or not os.environ.get("ASF_DATA"):
    raise SystemExit("Only for isolated V1.1 tests")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import msvcrt
import subprocess
import time
import webbrowser
import httpx
from alembic import command
from alembic.config import Config
from manage import DATA, STOP


def start():
    port = int(os.getenv("ASF_PORT", "8765"))
    address = f"http://127.0.0.1:{port}"
    with (DATA / "server.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        STOP.unlink(missing_ok=True)
        command.upgrade(Config("alembic.ini"), "head")
        from backend.app.ai.gateway import recover_pending
        recover_pending()
        children = []
        try:
            api = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    "backend.app.api:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                    "--no-access-log",
                ]
            )
            children.append(api)
            with httpx.Client(trust_env=False, timeout=1) as client:
                for _ in range(60):
                    if api.poll() is not None:
                        raise RuntimeError("API exited, check port")
                    try:
                        if client.get(address + "/api/v1/session").is_success:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("API startup timeout")
            children.append(
                subprocess.Popen([sys.executable, "-m", "backend.app.worker"])
            )
            print(address, flush=True)
            if os.getenv("ASF_BROWSER", "1") == "1":
                webbrowser.open(address)
            while not STOP.exists():
                if any(p.poll() is not None for p in children):
                    raise RuntimeError("ASF process exited")
                time.sleep(0.4)
        finally:
            for child in children:
                if child.poll() is None:
                    child.terminate()
                child.wait()
            STOP.unlink(missing_ok=True)


if __name__ == "__main__":
    start()
