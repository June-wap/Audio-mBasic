from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field

_DIGITS = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")

_ABBREVIATIONS: tuple[tuple[str, str], ...] = (
    (r"\bTP\.?\s*HCM\b", "Thành phố Hồ Chí Minh"),
    (r"\bTP\.?\s*HN\b", "Thành phố Hà Nội"),
    (r"\bPGS\.?\s*TS\.?\b", "Phó giáo sư Tiến sĩ"),
    (r"\bGS\.?\s*TS\.?\b", "Giáo sư Tiến sĩ"),
    (r"\bTS\.?\s+(?=[A-ZÀ-Ỹ])", "Tiến sĩ "),
    (r"\bThS\.?\s+(?=[A-ZÀ-Ỹ])", "Thạc sĩ "),
    (r"\bBS\.?\s+(?=[A-ZÀ-Ỹ])", "Bác sĩ "),
    (r"\bVN\b", "Việt Nam"),
    (r"\bv\.v\.?", "vân vân"),
    (r"\bđ/c\b", "địa chỉ"),
    (r"\bSĐT\b", "số điện thoại"),
    (r"\bCMND\b", "chứng minh nhân dân"),
    (r"\bCCCD\b", "căn cước công dân"),
)

_UNITS: tuple[tuple[str, str], ...] = (
    (r"(\d[\d.,]*)\s*km/h\b", r"\1 ki-lô-mét trên giờ"),
    (r"(\d[\d.,]*)\s*km\b", r"\1 ki-lô-mét"),
    (r"(\d[\d.,]*)\s*kg\b", r"\1 ki-lô-gam"),
    (r"(\d[\d.,]*)\s*cm\b", r"\1 xen-ti-mét"),
    (r"(\d[\d.,]*)\s*mm\b", r"\1 mi-li-mét"),
    (r"(\d[\d.,]*)\s*m\b", r"\1 mét"),
)

_ROMAN_CHAPTER_RE = re.compile(r"\b(Chương|chương|Phần|phần|Hồi|hồi)\s+([IVXLCDM]+)\b")
_DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")
_TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_PERCENT_RE = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*%")
_VND_RE = re.compile(r"\b(\d{1,3}(?:\.\d{3})+|\d+)\s*(?:đ|VNĐ|VND)\b", re.IGNORECASE)
_USD_RE = re.compile(r"\$(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?")
_DECIMAL_RE = re.compile(r"\b(\d+),(\d+)\b")
_THOUSANDS_RE = re.compile(r"\b\d{1,3}(?:\.\d{3})+\b")
_INTEGER_RE = re.compile(r"\b\d+\b")
_STAGE_DIRECTION_RE = re.compile(r"\[(?:nhạc nền|sfx|âm thanh|tiếng động|im lặng)[^\]]*\]", re.IGNORECASE)
_FOREIGN_OR_ACRONYM_RE = re.compile(r"\b[A-Z]{3,}\b")


def _read_three_digits(n: int, *, full_hundreds: bool) -> str:
    hundreds = n // 100
    tens = (n % 100) // 10
    ones = n % 10
    parts: list[str] = []

    if hundreds > 0 or full_hundreds:
        parts.append(f"{_DIGITS[hundreds]} trăm")
        if tens == 0 and ones > 0:
            parts.append("lẻ")

    if tens > 1:
        parts.append(f"{_DIGITS[tens]} mươi")
        if ones == 1:
            parts.append("mốt")
        elif ones == 4:
            parts.append("tư")
        elif ones == 5:
            parts.append("lăm")
        elif ones > 0:
            parts.append(_DIGITS[ones])
    elif tens == 1:
        parts.append("mười")
        if ones == 5:
            parts.append("lăm")
        elif ones > 0:
            parts.append(_DIGITS[ones])
    elif ones > 0:
        parts.append(_DIGITS[ones])

    return " ".join(parts)


def int_to_vietnamese(value: int) -> str:
    if value == 0:
        return "không"
    if value < 0:
        return f"âm {int_to_vietnamese(-value)}"

    scales = ("", "nghìn", "triệu", "tỷ")
    groups: list[int] = []
    n = value
    while n > 0:
        groups.append(n % 1000)
        n //= 1000

    parts: list[str] = []
    for idx in range(len(groups) - 1, -1, -1):
        grp = groups[idx]
        if grp == 0:
            continue
        full_hundreds = idx < len(groups) - 1
        words = _read_three_digits(grp, full_hundreds=full_hundreds)
        scale = scales[idx % len(scales)]
        if idx >= len(scales) and idx % len(scales) == 0:
            scale = "tỷ"
        parts.append(f"{words} {scale}".strip())
    return " ".join(parts)


def roman_to_int(roman: str) -> int | None:
    values = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    prev = 0
    for ch in reversed(roman.upper()):
        val = values.get(ch)
        if val is None:
            return None
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    return total if total > 0 else None


@dataclass(frozen=True)
class NormalizationChange:
    rule: str
    original: str
    replacement: str


@dataclass(frozen=True)
class NormalizedTextResult:
    original_text: str
    normalized_text: str
    original_sha256: str
    normalized_sha256: str
    changes: list[NormalizationChange] = field(default_factory=list)
    uncertain_pronunciations: list[str] = field(default_factory=list)


class VietnameseTextNormalizer:
    """
    Deterministic Vietnamese text normalizer for TTS (P12 AUDIO_EDIT).

    Preserves story meaning, plot, and character names while normalizing numbers,
    dates, times, currencies, percentages, abbreviations, and punctuation for clear speech.
    """

    def __init__(
        self,
        *,
        pronunciation_dict: dict[str, str] | None = None,
        strip_stage_directions: bool = True,
    ) -> None:
        self.pronunciation_dict = dict(pronunciation_dict or {})
        self.strip_stage_directions = strip_stage_directions

    def _apply_sub(
        self,
        text: str,
        pattern: str | re.Pattern[str],
        repl,
        rule_name: str,
        changes: list[NormalizationChange],
    ) -> str:
        regex = re.compile(pattern) if isinstance(pattern, str) else pattern

        def _wrapper(match: re.Match[str]) -> str:
            orig = match.group(0)
            rep = repl(match) if callable(repl) else match.expand(repl)
            if rep != orig:
                changes.append(NormalizationChange(rule=rule_name, original=orig, replacement=rep))
            return rep

        return regex.sub(_wrapper, text)

    def normalize(self, text: str) -> NormalizedTextResult:
        original_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        changes: list[NormalizationChange] = []

        # 1. Unicode NFC normalization
        out = unicodedata.normalize("NFC", text)
        out = out.replace("\r\n", "\n").replace("\r", "\n")

        # 2. Strip stage directions like [nhạc nền]
        if self.strip_stage_directions:
            out = self._apply_sub(out, _STAGE_DIRECTION_RE, "", "strip_stage_direction", changes)

        # 3. Custom pronunciation dictionary (exact token/phrase replacement)
        for src, dst in sorted(self.pronunciation_dict.items(), key=lambda kv: -len(kv[0])):
            if not src.strip():
                continue
            pat = re.compile(r"(?<!\w)" + re.escape(src) + r"(?!\w)")
            out = self._apply_sub(out, pat, dst, "pronunciation_dict", changes)

        # 4. Abbreviations
        for pat, rep in _ABBREVIATIONS:
            out = self._apply_sub(out, pat, rep, "abbreviation", changes)

        # 5. Dates (DD/MM/YYYY)
        def _date_repl(m: re.Match[str]) -> str:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            if 1 <= d <= 31 and 1 <= mo <= 12:
                return f"ngày {int_to_vietnamese(d)} tháng {int_to_vietnamese(mo)} năm {int_to_vietnamese(y)}"
            return m.group(0)

        out = self._apply_sub(out, _DATE_RE, _date_repl, "date", changes)

        # 6. Times (HH:MM)
        def _time_repl(m: re.Match[str]) -> str:
            h, mi = int(m.group(1)), int(m.group(2))
            if 0 <= h <= 23 and 0 <= mi <= 59:
                if mi == 0:
                    return f"{int_to_vietnamese(h)} giờ"
                return f"{int_to_vietnamese(h)} giờ {int_to_vietnamese(mi)} phút"
            return m.group(0)

        out = self._apply_sub(out, _TIME_RE, _time_repl, "time", changes)

        # 7. Currency (VND & USD)
        def _vnd_repl(m: re.Match[str]) -> str:
            num = int(m.group(1).replace(".", ""))
            return f"{int_to_vietnamese(num)} đồng"

        out = self._apply_sub(out, _VND_RE, _vnd_repl, "currency_vnd", changes)

        def _usd_repl(m: re.Match[str]) -> str:
            whole = int(m.group(1).replace(",", ""))
            frac = m.group(2)
            if frac:
                return f"{int_to_vietnamese(whole)} phẩy {int_to_vietnamese(int(frac))} đô la Mỹ"
            return f"{int_to_vietnamese(whole)} đô la Mỹ"

        out = self._apply_sub(out, _USD_RE, _usd_repl, "currency_usd", changes)

        # 8. Percentages
        def _pct_repl(m: re.Match[str]) -> str:
            raw = m.group(1).replace(".", ",")
            if "," in raw:
                left, right = raw.split(",", 1)
                return f"{int_to_vietnamese(int(left))} phẩy {int_to_vietnamese(int(right))} phần trăm"
            return f"{int_to_vietnamese(int(raw))} phần trăm"

        out = self._apply_sub(out, _PERCENT_RE, _pct_repl, "percent", changes)

        # 9. Units (km, kg, cm, m)
        for pat, rep in _UNITS:
            out = self._apply_sub(out, pat, rep, "unit", changes)

        # 10. Roman numerals in chapter/part headings
        def _roman_repl(m: re.Match[str]) -> str:
            val = roman_to_int(m.group(2))
            if val is None or val > 100:
                return m.group(0)
            return f"{m.group(1)} {int_to_vietnamese(val)}"

        out = self._apply_sub(out, _ROMAN_CHAPTER_RE, _roman_repl, "roman_numeral", changes)

        # 11. Vietnamese thousands separator (e.g. 10.000 -> mười nghìn)
        def _thousands_repl(m: re.Match[str]) -> str:
            num = int(m.group(0).replace(".", ""))
            return int_to_vietnamese(num)

        out = self._apply_sub(out, _THOUSANDS_RE, _thousands_repl, "thousands_number", changes)

        # 12. Decimal numbers with Vietnamese comma (e.g. 3,5 -> ba phẩy năm)
        def _decimal_repl(m: re.Match[str]) -> str:
            return f"{int_to_vietnamese(int(m.group(1)))} phẩy {int_to_vietnamese(int(m.group(2)))}"

        out = self._apply_sub(out, _DECIMAL_RE, _decimal_repl, "decimal_number", changes)

        # 13. Remaining standalone integers (up to 12 digits)
        def _int_repl(m: re.Match[str]) -> str:
            raw = m.group(0)
            if len(raw) > 12:
                return " ".join(_DIGITS[int(ch)] for ch in raw)
            return int_to_vietnamese(int(raw))

        out = self._apply_sub(out, _INTEGER_RE, _int_repl, "integer_number", changes)

        # 14. Punctuation & whitespace cleanup for natural TTS cadence
        out = out.replace("—", ", ").replace("–", ", ")
        out = re.sub(r"\.{4,}", "...", out)
        out = re.sub(r"[ \t]+", " ", out)
        out = re.sub(r" *\n *", "\n", out)
        out = re.sub(r"\n{3,}", "\n\n", out)
        out = out.strip()

        # Detect remaining all-caps acronyms as uncertain pronunciations
        uncertain = sorted(set(_FOREIGN_OR_ACRONYM_RE.findall(out)))

        normalized_sha = hashlib.sha256(out.encode("utf-8")).hexdigest()
        return NormalizedTextResult(
            original_text=text,
            normalized_text=out,
            original_sha256=original_sha,
            normalized_sha256=normalized_sha,
            changes=changes,
            uncertain_pronunciations=uncertain,
        )
