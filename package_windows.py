"""Build an offline Windows kit from the locked, installed project dependencies."""

import base64
import hashlib
import importlib.metadata
import json
from pathlib import Path
import struct
import sys
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parent
SITE = ROOT / ".venv/Lib/site-packages"
SKIP = {"pytest", "playwright", "pluggy", "iniconfig", "pygments"}


def files():
    for name in (
        "manage.py",
        "studio.pyw",
        "alembic.ini",
        "START.bat",
        "STUDIO.bat",
        "STOP.bat",
        "BACKUP.bat",
        "CHECK_VOICE.bat",
        "SETUP_KIT.bat",
        "docs/MASTER_PROMPT_LIBRARY.md",
        "docs/LOCAL_STUDIO.md",
    ):
        yield ROOT / name, name
    for folder, extensions in (
        ("backend", {".py", ".json", ".mako"}),
        ("frontend/dist", {".html", ".js", ".css", ".svg", ".woff2"}),
    ):
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and path.suffix in extensions:
                yield path, path.relative_to(ROOT).as_posix()
    lock = tomllib.loads((ROOT / "uv.lock").read_text("utf8"))
    locked = {(p["name"], p["version"]) for p in lock["package"]}
    for dist in importlib.metadata.distributions(path=[str(SITE)]):
        name = dist.name.lower().replace("_", "-")
        if name in SKIP:
            continue
        if (name, dist.version) not in locked:
            raise ValueError(f"Unpinned package {name}")
        for file in dist.files or []:
            if ".." in file.parts or file.suffix in {".pyc", ".log"}:
                continue
            if file.name in {"RECORD", "direct_url.json", "uv_cache.json"}:
                continue
            path = file.locate()
            if not file.hash or file.hash.mode != "sha256":
                continue
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(path.read_bytes()).digest())
                .decode()
                .rstrip("=")
            )
            if digest != file.hash.value:
                raise ValueError(f"Modified package file {file}")
            yield path, "runtime/" + file.as_posix()


def build():
    if (
        sys.version_info[:2] != (3, 12)
        or sys.platform != "win32"
        or struct.calcsize("P") != 8
    ):
        raise RuntimeError("Use Windows x64 Python 3.12")
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise RuntimeError("Build frontend first")
    target = ROOT / "outputs/ASF-Studio-Windows-x64.zip"
    target.parent.mkdir(exist_ok=True)
    temp = target.with_suffix(".partial")
    manifest = {}
    with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, name in sorted(files(), key=lambda item: item[1]):
            if (
                path.resolve() != path
                or not path.is_relative_to(ROOT)
                or name in manifest
            ):
                raise ValueError(name)
            data = path.read_bytes()
            manifest[name] = hashlib.sha256(data).hexdigest()
            archive.writestr(name, data)
        archive.writestr("checksums.json", json.dumps(manifest, indent=2))
    with zipfile.ZipFile(temp) as archive:
        if archive.testzip():
            raise ValueError("Archive checksum failure")
    temp.replace(target)
    print(
        len(manifest),
        "files",
        target.name,
        hashlib.sha256(target.read_bytes()).hexdigest(),
    )


if __name__ == "__main__":
    build()
