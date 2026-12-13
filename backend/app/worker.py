import logging
from threading import Event, Thread
from time import sleep
from uuid import uuid4

from . import queue
from .mock import MockGateway

WORKER = uuid4().hex


def renew(task, stop):
    while not stop.wait(queue.LEASE / 3):
        if not queue.heartbeat(task):
            return


def tick(delay=0):
    task = queue.claim(WORKER)
    if task is None:
        return False
    stop = Event()
    pulse = Thread(target=renew, args=(task, stop), daemon=True)
    pulse.start()
    try:
        previous, parents = queue.checkpoint(task["job_id"])
        result = MockGateway().run(task["stage"], task["config_snapshot"], previous)
        sleep(delay)
        queue.finish(task, result, parents)
    except OSError as exc:
        queue.fail(task, f"Lỗi đọc/ghi đĩa ({exc.errno})", transient=True)
    except ValueError as exc:
        queue.fail(task, str(exc))
    except Exception as exc:
        logging.exception("Worker step failed")
        queue.fail(task, f"Lỗi xử lý {type(exc).__name__}")
    finally:
        stop.set()
        pulse.join()
    return True


if __name__ == "__main__":
    while True:
        if not tick(1):
            sleep(0.5)
