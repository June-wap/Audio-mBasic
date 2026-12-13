from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from backend.app.audio.contracts import AudioPipelineError, ScriptChapter

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[,;:])\s+")
_WORD_RE = re.compile(r"\S+")


@dataclass(frozen=True)
class AudioSegmentSpec:
    segment_index: int
    chapter_ordinal: int
    text: str
    char_count: int
    word_count: int
    pause_after_ms: int
    text_sha256: str


@dataclass(frozen=True)
class SegmentationResult:
    segments: list[AudioSegmentSpec]
    total_chars: int
    total_words: int
    estimated_duration_minutes: float
    within_target_30_60_min: bool


class AudioSegmenter:
    """
    Splits normalized Vietnamese chapters into TTS-safe segments without cutting
    mid-word, preserving paragraph/sentence/chapter pauses.
    """

    def __init__(
        self,
        *,
        max_chars: int = 1200,
        min_chars: int = 120,
        pause_sentence_ms: int = 350,
        pause_paragraph_ms: int = 750,
        pause_chapter_ms: int = 1300,
        words_per_minute: float = 230.0,
    ) -> None:
        if max_chars < 40:
            raise AudioPipelineError(
                "INVALID_SEGMENT_LIMIT",
                "max_chars must be at least 40.",
                status=400,
            )
        self.max_chars = max_chars
        self.min_chars = min(min_chars, max_chars // 2)
        self.pause_sentence_ms = pause_sentence_ms
        self.pause_paragraph_ms = pause_paragraph_ms
        self.pause_chapter_ms = pause_chapter_ms
        self.words_per_minute = max(60.0, words_per_minute)

    def _split_long_piece(self, piece: str) -> list[str]:
        piece = piece.strip()
        if len(piece) <= self.max_chars:
            return [piece] if piece else []

        # Try clause boundary first
        clauses = [c.strip() for c in _CLAUSE_SPLIT_RE.split(piece) if c.strip()]
        if len(clauses) > 1:
            chunks: list[str] = []
            buf = ""
            for clause in clauses:
                if len(clause) > self.max_chars:
                    if buf:
                        chunks.append(buf)
                        buf = ""
                    chunks.extend(self._split_by_words(clause))
                elif not buf:
                    buf = clause
                elif len(buf) + 1 + len(clause) <= self.max_chars:
                    buf = f"{buf} {clause}"
                else:
                    chunks.append(buf)
                    buf = clause
            if buf:
                chunks.append(buf)
            return chunks

        return self._split_by_words(piece)

    def _split_by_words(self, text: str) -> list[str]:
        words = _WORD_RE.findall(text)
        chunks: list[str] = []
        buf = ""
        for word in words:
            if len(word) > self.max_chars:
                # Extreme single-token fallback (never happens in normal Vietnamese prose)
                if buf:
                    chunks.append(buf)
                    buf = ""
                for i in range(0, len(word), self.max_chars):
                    chunks.append(word[i : i + self.max_chars])
            elif not buf:
                buf = word
            elif len(buf) + 1 + len(word) <= self.max_chars:
                buf = f"{buf} {word}"
            else:
                chunks.append(buf)
                buf = word
        if buf:
            chunks.append(buf)
        return chunks

    def segment_chapters(self, chapters: list[ScriptChapter]) -> SegmentationResult:
        ordered = sorted(chapters, key=lambda c: c.ordinal)
        segments: list[AudioSegmentSpec] = []
        seg_idx = 0

        for ch_pos, chapter in enumerate(ordered):
            is_last_chapter = ch_pos == len(ordered) - 1
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", chapter.text.strip()) if p.strip()]
            if not paragraphs:
                continue

            for p_pos, paragraph in enumerate(paragraphs):
                is_last_para = p_pos == len(paragraphs) - 1
                sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(paragraph) if s.strip()]

                para_chunks: list[str] = []
                buf = ""
                for sent in sentences:
                    if len(sent) > self.max_chars:
                        if buf:
                            para_chunks.append(buf)
                            buf = ""
                        para_chunks.extend(self._split_long_piece(sent))
                    elif not buf:
                        buf = sent
                    elif len(buf) + 1 + len(sent) <= self.max_chars:
                        buf = f"{buf} {sent}"
                    else:
                        para_chunks.append(buf)
                        buf = sent
                if buf:
                    para_chunks.append(buf)

                for c_pos, chunk_text in enumerate(para_chunks):
                    is_last_chunk_in_para = c_pos == len(para_chunks) - 1
                    if is_last_chunk_in_para and is_last_para and not is_last_chapter:
                        pause_ms = self.pause_chapter_ms
                    elif is_last_chunk_in_para and not is_last_para:
                        pause_ms = self.pause_paragraph_ms
                    elif is_last_chunk_in_para and is_last_para and is_last_chapter:
                        pause_ms = 0
                    else:
                        pause_ms = self.pause_sentence_ms

                    words = _WORD_RE.findall(chunk_text)
                    segments.append(
                        AudioSegmentSpec(
                            segment_index=seg_idx,
                            chapter_ordinal=chapter.ordinal,
                            text=chunk_text,
                            char_count=len(chunk_text),
                            word_count=len(words),
                            pause_after_ms=pause_ms,
                            text_sha256=hashlib.sha256(chunk_text.encode("utf-8")).hexdigest(),
                        )
                    )
                    seg_idx += 1

        if not segments:
            raise AudioPipelineError(
                "EMPTY_SCRIPT",
                "No speakable audio segments could be extracted from script.",
                status=400,
            )

        total_chars = sum(s.char_count for s in segments)
        total_words = sum(s.word_count for s in segments)
        pause_minutes = sum(s.pause_after_ms for s in segments) / 60_000.0
        est_minutes = (total_words / self.words_per_minute) + pause_minutes

        return SegmentationResult(
            segments=segments,
            total_chars=total_chars,
            total_words=total_words,
            estimated_duration_minutes=round(est_minutes, 2),
            within_target_30_60_min=(30.0 <= est_minutes <= 60.0),
        )
