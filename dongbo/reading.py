"""한자 → 한글 음역 (조문 제목 한글 검색용).

`hanja_reading.json`: 단일 한자 → 한국어 음 리스트. 첫 음을 대표로 사용하되,
문맥상 자주 갈리는 몇 글자는 한의서 관례음으로 고정한다.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

_PATH = Path(__file__).resolve().parent / "hanja_reading.json"
_TABLE: dict[str, list[str]] = json.loads(_PATH.read_text(encoding="utf-8")) if _PATH.exists() else {}

# 다음자(多音字) 중 한의서에서 굳어진 음으로 고정
_FIXED = {
    "不": "불", "數": "삭", "行": "행", "惡": "오", "中": "중", "食": "식",
    "見": "견", "宿": "숙", "咳": "해", "藏": "장", "臟": "장", "腑": "부",
    "泄": "설", "便": "변", "難": "난", "亂": "란", "痛": "통", "度": "도",
    "北": "북", "復": "복", "則": "즉", "說": "설", "樂": "락", "降": "강",
}


@lru_cache(maxsize=8192)
def to_hangul(text: str) -> str:
    """한자 문자열을 한글 음으로. 한자가 아닌 문자는 그대로."""
    out = []
    for ch in text:
        if ch in _FIXED:
            out.append(_FIXED[ch])
        elif ch in _TABLE and _TABLE[ch]:
            out.append(_TABLE[ch][0])
        else:
            out.append(ch)
    return "".join(out)
