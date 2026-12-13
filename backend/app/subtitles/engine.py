from __future__ import annotations

import re
from dataclasses import dataclass

from backend.app.audio.assembler import SegmentTimelineEntry
from backend.app.audio.contracts import AudioPipelineError

_WORD_RE = re.compile(r"\S+")


class SubtitleValidationError(AudioPipelineError):
    def __init__(self, message: str) -> None:
        super().__init__("SUBTITLE_VALIDATION_FAILED", message, status=422, retryable=False)


@dataclass(frozen=True)
class SubtitleCue:
    index: int
    start_ms: int
    end_ms: int
    lines: tuple[str, ...]
    segment_index: int
    chapter_ordinal: int

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


class SubtitleEngine:
    """
    Generates synchronized Vietnamese subtitle cues from measured audio segment timelines.

    Guarantees (FR09):
    - Timestamps derived from measured audio duration (and word timings when available).
    - Strictly monotonic, non-overlapping cues.
    - No cue exceeds total measured audio duration.
    """

    def __init__(
        self,
        *,
        max_chars_per_line: int = 42,
        max_lines: int = 2,
        min_cue_duration_ms: int = 350,
    ) -> None:
        self.max_chars_per_line = max(16, max_chars_per_line)
        self.max_lines = max(1, max_lines)
        self.min_cue_duration_ms = max(100, min_cue_duration_ms)

    def _wrap_cue_lines(self, words: list[str]) -> tuple[str, ...]:
        lines: list[str] = []
        current = ""
        for w in words:
            if not current:
                current = w
            elif len(current) + 1 + len(w) <= self.max_chars_per_line:
                current = f"{current} {w}"
            else:
                lines.append(current)
                current = w
        if current:
            lines.append(current)
        if len(lines) > self.max_lines:
            merged = lines[: self.max_lines - 1]
            merged.append(" ".join(lines[self.max_lines - 1 :]))
            return tuple(merged)
        return tuple(lines)

    def _split_words_into_cues(self, words: list[str]) -> list[list[str]]:
        max_cue_chars = self.max_chars_per_line * self.max_lines
        cues: list[list[str]] = []
        buf: list[str] = []
        buf_len = 0

        for w in words:
            add_len = len(w) + (1 if buf else 0)
            if buf and buf_len + add_len > max_cue_chars:
                cues.append(buf)
                buf = [w]
                buf_len = len(w)
            else:
                buf.append(w)
                buf_len += add_len
            # Natural break on sentence-ending punctuation if cue already substantial
            if buf and w.endswith((".", "!", "?", "…")) and buf_len >= self.max_chars_per_line // 2:
                cues.append(buf)
                buf = []
                buf_len = 0

        if buf:
            cues.append(buf)
        return cues

    def generate(
        self,
        timeline: list[SegmentTimelineEntry],
        *,
        total_audio_duration_ms: int,
    ) -> list[SubtitleCue]:
        if total_audio_duration_ms <= 0:
            raise SubtitleValidationError("total_audio_duration_ms must be > 0.")

        cues: list[SubtitleCue] = []
        cue_index = 1
        prev_end_ms = 0

        for entry in sorted(timeline, key=lambda e: e.segment_index):
            words = _WORD_RE.findall(entry.text)
            if not words:
                continue

            seg_start = max(prev_end_ms, min(entry.start_ms, total_audio_duration_ms - 1))
            seg_end = min(entry.end_ms, total_audio_duration_ms)
            if seg_end <= seg_start:
                continue

            word_groups = self._split_words_into_cues(words)
            if not word_groups:
                continue

            # If exact word timings match word count, align cues directly to word boundaries
            use_word_timings = len(entry.word_timings) == len(words)
            if use_word_timings:
                word_cursor = 0
                for g_idx, group in enumerate(word_groups):
                    first_wt = entry.word_timings[word_cursor]
                    last_wt = entry.word_timings[word_cursor + len(group) - 1]
                    word_cursor += len(group)

                    start_ms = max(prev_end_ms, seg_start, min(first_wt.start_ms, seg_end - 1))
                    end_ms = min(seg_end, max(start_ms + 1, last_wt.end_ms))
                    if g_idx == len(word_groups) - 1:
                        end_ms = min(seg_end, max(end_ms, start_ms + 1))

                    cues.append(
                        SubtitleCue(
                            index=cue_index,
                            start_ms=start_ms,
                            end_ms=end_ms,
                            lines=self._wrap_cue_lines(group),
                            segment_index=entry.segment_index,
                            chapter_ordinal=entry.chapter_ordinal,
                        )
                    )
                    prev_end_ms = end_ms
                    cue_index += 1
            else:
                seg_dur = seg_end - seg_start
                weights = [max(1, sum(len(w) for w in g)) for g in word_groups]
                total_weight = sum(weights)
                cursor = seg_start

                for g_idx, (group, weight) in enumerate(zip(word_groups, weights)):
                    start_ms = max(prev_end_ms, cursor)
                    if g_idx == len(word_groups) - 1:
                        end_ms = seg_end
                    else:
                        alloc = max(1, int(round(seg_dur * (weight / total_weight))))
                        remaining_cues = len(word_groups) - g_idx - 1
                        end_ms = min(seg_end - remaining_cues, start_ms + alloc)
                        end_ms = max(start_ms + 1, end_ms)

                    if end_ms > total_audio_duration_ms:
                        end_ms = total_audio_duration_ms
                    if end_ms <= start_ms:
                        continue

                    cues.append(
                        SubtitleCue(
                            index=cue_index,
                            start_ms=start_ms,
                            end_ms=end_ms,
                            lines=self._wrap_cue_lines(group),
                            segment_index=entry.segment_index,
                            chapter_ordinal=entry.chapter_ordinal,
                        )
                    )
                    cursor = end_ms
                    prev_end_ms = end_ms
                    cue_index += 1

        self.validate(cues, total_audio_duration_ms=total_audio_duration_ms)
        return cues

    @staticmethod
    def validate(cues: list[SubtitleCue], *, total_audio_duration_ms: int) -> None:
        if not cues:
            raise SubtitleValidationError("Subtitle cue list must not be empty.")
        prev_end = 0
        for expected_idx, cue in enumerate(cues, start=1):
            if cue.index != expected_idx:
                raise SubtitleValidationError(
                    f"Cue index mismatch: expected {expected_idx}, got {cue.index}."
                )
            if not cue.text.strip():
                raise SubtitleValidationError(f"Cue #{cue.index} has empty text.")
            if cue.start_ms < 0:
                raise SubtitleValidationError(f"Cue #{cue.index} has negative start_ms={cue.start_ms}.")
            if cue.end_ms <= cue.start_ms:
                raise SubtitleValidationError(
                    f"Cue #{cue.index} has non-positive duration ({cue.start_ms} -> {cue.end_ms})."
                )
            if cue.start_ms < prev_end:
                raise SubtitleValidationError(
                    f"Cue #{cue.index} overlaps previous cue (start {cue.start_ms} < prev end {prev_end})."
                )
            if cue.end_ms > total_audio_duration_ms:
                raise SubtitleValidationError(
                    f"Cue #{cue.index} exceeds audio duration ({cue.end_ms}ms > {total_audio_duration_ms}ms)."
                )
            prev_end = cue.end_ms
