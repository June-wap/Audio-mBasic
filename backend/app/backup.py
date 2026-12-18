"""Filter event messages on output and compact old SQLite pages in copies only."""

import re

_LOG_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{12,}|AIza[0-9A-Za-z_\-]{16,}|ghp_[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._\-]{12,})"
)


def clean_message(message):
    return _LOG_SECRET_RE.sub("[REDACTED]", message) if message else message


def copy_database(src, dest):
    src.backup(dest)
    dest.execute("PRAGMA secure_delete=ON")
    if dest.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'"
    ).fetchone():
        dest.create_function("clean_message", 1, clean_message)
        dest.execute(
            "UPDATE events SET message=clean_message(message) WHERE message IS NOT NULL AND message!=clean_message(message)"
        )
        dest.commit()
    dest.execute("VACUUM")
    if dest.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise RuntimeError("Backup integrity check failed")
