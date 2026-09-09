"""한자 텍스트 정규화: BOM/태그 제거, NFKC, 이체자 폴딩."""
from __future__ import annotations

import re
import unicodedata

# HWPML 인라인 태그 (자기닫힘 포함)
_TAG_RE = re.compile(r"<[^>]+>")
_BOM = "﻿"

# 자주 나오는 한자 이체자(異體字) → 대표자 폴딩.
# 온톨로지 이명과 XML 원문의 표기 차이를 흡수하기 위한 최소 집합.
# 좌변(원문/이명에 등장하는 이형) → 우변(대표자). 양쪽 소스에 같은 함수를
# 적용하므로 "어느 쪽으로 통일하는가"만 일관되면 된다.
_VARIANTS = {
    "黃": "黄", "眞": "真", "並": "并", "尙": "尚", "涼": "凉",
    "污": "汚", "峯": "峰", "册": "冊", "槪": "概", "淨": "净",
    "醬": "酱", "盃": "杯", "溫": "温", "爲": "为", "旣": "既",
    "卽": "即", "戶": "户", "揷": "插", "脈": "脉", "痙": "痉",
    "廱": "癰", "癕": "癰",
}
_VARIANTS = {k: v for k, v in _VARIANTS.items() if len(k) == 1 and len(v) == 1 and k != v}
_VAR_TABLE = str.maketrans(_VARIANTS)


def strip_tags(text: str) -> str:
    """HWPML 인라인 태그 제거 (<TAB/>, <FWSPACE/>, <PAGENUM .../> 등)."""
    return _TAG_RE.sub("", text)


def fold(text: str) -> str:
    """NFKC 정규화 + 이체자 폴딩 + BOM/제어문자 정리.

    처방 원문과 온톨로지 이명 양쪽에 동일하게 적용해야 매칭이 성립한다.
    """
    if not text:
        return ""
    text = text.replace(_BOM, "")
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(_VAR_TABLE)
    # 제로폭·서식 문자 제거
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    return text


_HANJA_RE = re.compile(r"[㐀-䶿一-鿿豈-﫿]")


def is_hanja(ch: str) -> bool:
    return bool(_HANJA_RE.match(ch))


def hanja_only(text: str) -> bool:
    """문자열이 한자로만 이루어졌는지."""
    return bool(text) and all(_HANJA_RE.match(c) for c in text)
