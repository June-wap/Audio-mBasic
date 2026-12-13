from __future__ import annotations

import hashlib
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from backend.app.subtitles.engine import SubtitleCue, SubtitleValidationError

_SRT_TIME_RE = re.compile(
    r"^(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})$"
)
_ASS_DIALOGUE_RE = re.compile(
    r"^Dialogue:\s*\d+,(\d+):(\d{2}):(\d{2})\.(\d{2}),(\d+):(\d{2}):(\d{2})\.(\d{2}),[^,]*,[^,]*,\d+,\d+,\d+,[^,]*,(.*)$"
)


@dataclass(frozen=True)
class SubtitleExportResult:
    format: str
    path: Path
    sha256: str
    size_bytes: int
    cue_count: int


@dataclass(frozen=True)
class ASSStyleConfig:
    title: str = "AI Story Factory Subtitles"
    font_name: str = "Arial"
    font_size: int = 48
    play_res_x: int = 1920
    play_res_y: int = 1080
    primary_colour: str = "&H00FFFFFF"
    outline_colour: str = "&H00000000"
    back_colour: str = "&H80000000"
    outline: int = 2
    shadow: int = 1
    alignment: int = 2
    margin_v: int = 48


def format_srt_timestamp(ms: int) -> str:
    if ms < 0:
        ms = 0
    hours = ms // 3_600_000
    rem = ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1000
    millis = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def format_ass_timestamp(ms: int) -> str:
    if ms < 0:
        ms = 0
    hours = ms // 3_600_000
    rem = ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    seconds = rem // 1000
    centis = (rem % 1000) // 10
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centis:02d}"


def _atomic_write_utf8(target: Path, content: str) -> tuple[str, int]:
    resolved = Path(target).resolve()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    data = content.encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=resolved.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, resolved)
        return hashlib.sha256(data).hexdigest(), len(data)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def render_srt(cues: list[SubtitleCue]) -> str:
    blocks: list[str] = []
    for cue in cues:
        start_str = format_srt_timestamp(cue.start_ms)
        end_str = format_srt_timestamp(cue.end_ms)
        blocks.append(f"{cue.index}\n{start_str} --> {end_str}\n{cue.text}")
    return "\n\n".join(blocks) + "\n"


def export_srt(cues: list[SubtitleCue], output_path: Path) -> SubtitleExportResult:
    if not cues:
        raise SubtitleValidationError("Cannot export empty SRT cue list.")
    content = render_srt(cues)
    sha256, size = _atomic_write_utf8(output_path, content)
    return SubtitleExportResult(
        format="srt",
        path=Path(output_path).resolve(),
        sha256=sha256,
        size_bytes=size,
        cue_count=len(cues),
    )


def render_ass(cues: list[SubtitleCue], *, style: ASSStyleConfig | None = None) -> str:
    cfg = style or ASSStyleConfig()
    header = "\n".join(
        [
            "[Script Info]",
            f"Title: {cfg.title}",
            "ScriptType: v4.00+",
            f"PlayResX: {cfg.play_res_x}",
            f"PlayResY: {cfg.play_res_y}",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Default,{cfg.font_name},{cfg.font_size},{cfg.primary_colour},&H000000FF,"
                f"{cfg.outline_colour},{cfg.back_colour},0,0,0,0,100,100,0,0,1,{cfg.outline},{cfg.shadow},"
                f"{cfg.alignment},40,40,{cfg.margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )
    events: list[str] = []
    for cue in cues:
        start_str = format_ass_timestamp(cue.start_ms)
        end_str = format_ass_timestamp(cue.end_ms)
        escaped_lines = [line.replace("{", "(").replace("}", ")") for line in cue.lines]
        text = r"\N".join(escaped_lines)
        events.append(f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{text}")
    return header + "\n" + "\n".join(events) + "\n"


def export_ass(
    cues: list[SubtitleCue],
    output_path: Path,
    *,
    style: ASSStyleConfig | None = None,
) -> SubtitleExportResult:
    if not cues:
        raise SubtitleValidationError("Cannot export empty ASS cue list.")
    content = render_ass(cues, style=style)
    sha256, size = _atomic_write_utf8(output_path, content)
    return SubtitleExportResult(
        format="ass",
        path=Path(output_path).resolve(),
        sha256=sha256,
        size_bytes=size,
        cue_count=len(cues),
    )


def parse_srt(content: str) -> list[tuple[int, int, int, str]]:
    """Lightweight SRT parser returning (index, start_ms, end_ms, text) tuples for verification."""
    blocks = [b.strip() for b in re.split(r"\r?\n\r?\n", content.strip()) if b.strip()]
    parsed: list[tuple[int, int, int, str]] = []
    for block in blocks:
        lines = block.splitlines()
        if len(lines) < 3:
            raise SubtitleValidationError(f"Malformed SRT block: {block!r}")
        idx = int(lines[0].strip())
        m = _SRT_TIME_RE.match(lines[1].strip())
        if not m:
            raise SubtitleValidationError(f"Malformed SRT timestamp line: {lines[1]!r}")
        sh, sm, ss, sms, eh, em, es, ems = (int(x) for x in m.groups())
        start_ms = ((sh * 3600) + (sm * 60) + ss) * 1000 + sms
        end_ms = ((eh * 3600) + (em * 60) + es) * 1000 + ems
        text = "\n".join(lines[2:])
        parsed.append((idx, start_ms, end_ms, text))
    return parsed


def parse_ass_dialogues(content: str) -> list[tuple[int, int, str]]:
    """Lightweight ASS dialogue parser returning (start_ms, end_ms, text) tuples for verification."""
    parsed: list[tuple[int, int, str]] = []
    for line in content.splitlines():
        m = _ASS_DIALOGUE_RE.match(line.strip())
        if not m:
            continue
        sh, sm, ss, scs, eh, em, es, ecs = (int(x) for x in m.groups()[:8])
        start_ms = ((sh * 3600) + (sm * 60) + ss) * 1000 + scs * 10
        end_ms = ((eh * 3600) + (em * 60) + es) * 1000 + ecs * 10
        parsed.append((start_ms, end_ms, m.group(9)))
    return parsed
