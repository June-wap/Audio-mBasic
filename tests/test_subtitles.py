from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.audio import SegmentTimelineEntry
from backend.app.subtitles import (
    ASSStyleConfig,
    SubtitleCue,
    SubtitleEngine,
    SubtitleValidationError,
    export_ass,
    export_srt,
    format_ass_timestamp,
    format_srt_timestamp,
    parse_ass_dialogues,
    parse_srt,
)
from backend.app.tts import WordTiming


def test_subtitle_timestamps_monotonic_non_overlapping_and_bounded() -> None:
    timeline = [
        SegmentTimelineEntry(
            segment_index=0,
            chapter_ordinal=1,
            text="Đêm tối bao phủ con đường làng vắng lặng, chỉ còn tiếng gió rít qua kẽ lá.",
            start_ms=0,
            end_ms=4200,
            audio_duration_ms=4200,
            pause_after_ms=350,
            word_timings=[],
        ),
        SegmentTimelineEntry(
            segment_index=1,
            chapter_ordinal=1,
            text="Minh bước chậm lại trước cánh cổng sắt gỉ sét và lắng nghe thật kỹ.",
            start_ms=4550,
            end_ms=8900,
            audio_duration_ms=4350,
            pause_after_ms=0,
            word_timings=[],
        ),
    ]
    engine = SubtitleEngine(max_chars_per_line=36, max_lines=2)
    cues = engine.generate(timeline, total_audio_duration_ms=8900)

    assert len(cues) >= 2
    assert cues[0].start_ms >= 0
    assert cues[-1].end_ms <= 8900
    for prev, curr in zip(cues, cues[1:]):
        assert prev.end_ms <= curr.start_ms
        assert curr.start_ms < curr.end_ms


def test_subtitle_word_timing_alignment() -> None:
    words = ["Xin", "chào", "tất", "cả", "các", "bạn."]
    timings = [
        WordTiming(word=w, start_ms=i * 300, end_ms=i * 300 + 250)
        for i, w in enumerate(words)
    ]
    timeline = [
        SegmentTimelineEntry(
            segment_index=0,
            chapter_ordinal=1,
            text=" ".join(words),
            start_ms=0,
            end_ms=1800,
            audio_duration_ms=1800,
            pause_after_ms=0,
            word_timings=timings,
        )
    ]
    engine = SubtitleEngine(max_chars_per_line=42, max_lines=2)
    cues = engine.generate(timeline, total_audio_duration_ms=1800)

    assert len(cues) == 1
    assert cues[0].start_ms == 0
    assert cues[0].end_ms == 1750
    assert "Xin chào tất cả các bạn." in cues[0].text


def test_subtitle_validation_rejects_overlap_and_overflow() -> None:
    overlapping = [
        SubtitleCue(index=1, start_ms=0, end_ms=2000, lines=("Dòng một",), segment_index=0, chapter_ordinal=1),
        SubtitleCue(index=2, start_ms=1500, end_ms=3000, lines=("Dòng hai",), segment_index=0, chapter_ordinal=1),
    ]
    with pytest.raises(SubtitleValidationError):
        SubtitleEngine.validate(overlapping, total_audio_duration_ms=5000)

    overflow = [
        SubtitleCue(index=1, start_ms=0, end_ms=5500, lines=("Vượt thời lượng",), segment_index=0, chapter_ordinal=1),
    ]
    with pytest.raises(SubtitleValidationError):
        SubtitleEngine.validate(overflow, total_audio_duration_ms=5000)


def test_srt_and_ass_export_roundtrip_utf8_vietnamese(tmp_path: Path) -> None:
    assert format_srt_timestamp(3_661_234) == "01:01:01,234"
    assert format_ass_timestamp(3_661_234) == "1:01:01.23"

    cues = [
        SubtitleCue(
            index=1,
            start_ms=0,
            end_ms=2150,
            lines=("Chương một: Khởi đầu", "Giữa đêm mưa bão."),
            segment_index=0,
            chapter_ordinal=1,
        ),
        SubtitleCue(
            index=2,
            start_ms=2500,
            end_ms=4800,
            lines=("Tiếng chuông vang lên đúng nửa đêm.",),
            segment_index=1,
            chapter_ordinal=1,
        ),
    ]

    srt_path = tmp_path / "story.srt"
    ass_path = tmp_path / "story.ass"

    srt_res = export_srt(cues, srt_path)
    ass_res = export_ass(cues, ass_path, style=ASSStyleConfig(title="Truyện Audio Tiếng Việt"))

    assert srt_res.cue_count == 2 and len(srt_res.sha256) == 64
    assert ass_res.cue_count == 2 and len(ass_res.sha256) == 64

    parsed_srt = parse_srt(srt_path.read_text(encoding="utf-8"))
    assert parsed_srt == [
        (1, 0, 2150, "Chương một: Khởi đầu\nGiữa đêm mưa bão."),
        (2, 2500, 4800, "Tiếng chuông vang lên đúng nửa đêm."),
    ]

    ass_text = ass_path.read_text(encoding="utf-8")
    assert "[Script Info]" in ass_text
    assert "[V4+ Styles]" in ass_text
    assert "[Events]" in ass_text
    parsed_ass = parse_ass_dialogues(ass_text)
    assert parsed_ass == [
        (0, 2150, r"Chương một: Khởi đầu\NGiữa đêm mưa bão."),
        (2500, 4800, "Tiếng chuông vang lên đúng nửa đêm."),
    ]
