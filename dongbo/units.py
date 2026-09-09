"""고전 도량형 파싱: 한자 수사 + 兩/錢/分 등 → 공통 기준값(分, fun).

- 무게 단위는 分으로 환산 (1兩 = 10錢 = 100分, 1斤 = 16兩).
- 개수/부피 단위(粒·箇·片·枚·條·握·匙·撮·盞·升...)는 환산 불가 → weight=None 으로 표시하고
  벡터화 단계에서 균등분배로 대체한다.
- ``各`` 은 "직전(마지막 용량 토큰 이후) 약재 각각" 을 의미.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_DIGIT = {"零": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9}

# 무게 단위 → 分 환산 계수
_WEIGHT_UNIT_TO_FUN = {
    "斤": 1600.0,
    "兩": 100.0,
    "錢": 10.0,
    "分": 1.0,
    "字": 2.5,     # 1錢 = 4字 (관행)
    "銖": 100.0 / 24.0,
}
# 개수/부피 단위 (환산 불가, 존재만 기록)
_COUNT_UNITS = set("粒箇個介枚片條握匙撮抄盞杯合升斗束枝葉莖箸節顆團塊丸個朶")

_NUM_RE = re.compile(r"[零一二三四五六七八九十百千半]+")


def parse_cn_number(s: str) -> float | None:
    """한자 수사 → 실수. '二兩半' 류의 '半' 접미는 +0.5. 실패 시 None."""
    if not s:
        return None
    if s == "半":
        return 0.5
    half = 0.0
    if s.endswith("半"):
        half = 0.5
        s = s[:-1]
    if not s:
        return half or 0.5

    total = 0
    section = 0
    current = 0
    for ch in s:
        if ch in _DIGIT:
            current = _DIGIT[ch]
        elif ch == "十":
            section += (current or 1) * 10
            current = 0
        elif ch == "百":
            section += (current or 1) * 100
            current = 0
        elif ch == "千":
            total += (section + (current or 1) * 1000)
            section = 0
            current = 0
        else:
            return None
    val = total + section + current
    return val + half if (val or half) else None


@dataclass
class Dose:
    raw: str
    qty: float | None          # 수량 (수사 파싱값)
    unit: str | None           # 원 단위 (兩/錢/分/粒/箇...)
    fun: float | None          # 分 환산값 (무게 단위일 때만)
    each: bool = False          # 各 여부

    @property
    def weighable(self) -> bool:
        return self.fun is not None


# 용량 토큰: [各] <수사> <단위> [<수사> <단위> ...]  (예: 二兩半, 一錢半, 各五分, 三兩二錢)
_DOSE_TOKEN_RE = re.compile(
    r"(各)?"
    r"((?:[零一二三四五六七八九十百千]+(?:斤|兩|錢|分|字|銖|銭))+"
    r"(?:[零一二三四五六七八九十百千半]+)?"
    r"(?:斤|兩|錢|分|字|銖)?半?"
    r"|各?[零一二三四五六七八九十百千]+(?:粒|箇|個|介|枚|片|條|握|匙|撮|抄|盞|杯|合|升|斗|束|枝|莖|節|顆|團|塊|朶))"
)


def parse_dose(token: str) -> Dose:
    """'二兩半' / '各五分' / '三兩二錢' / '七粒' → Dose."""
    raw = token
    each = token.startswith("各")
    token = token[1:] if each else token

    # 무게 단위: 여러 (수사+단위) 쌍을 分으로 누적
    fun = 0.0
    last_unit = None
    matched_any = False
    pos = 0
    pair_re = re.compile(r"([零一二三四五六七八九十百千]+)(斤|兩|錢|分|字|銖)")
    for m in pair_re.finditer(token):
        n = parse_cn_number(m.group(1))
        if n is None:
            continue
        fun += n * _WEIGHT_UNIT_TO_FUN[m.group(2)]
        last_unit = m.group(2)
        matched_any = True
        pos = m.end()
    # 꼬리의 '半' (예: 二兩半 → 위 루프가 二兩 처리 후 남은 '半')
    tail = token[pos:]
    if tail.startswith("半") and last_unit:
        fun += 0.5 * _WEIGHT_UNIT_TO_FUN[last_unit]
        matched_any = True
        tail = tail[1:]

    if matched_any:
        return Dose(raw=raw, qty=fun / _WEIGHT_UNIT_TO_FUN["分"], unit=last_unit, fun=fun, each=each)

    # 개수/부피 단위
    m = re.match(r"([零一二三四五六七八九十百千半]+)\s*(.)", token)
    if m and m.group(2) in _COUNT_UNITS:
        return Dose(raw=raw, qty=parse_cn_number(m.group(1)), unit=m.group(2), fun=None, each=each)

    return Dose(raw=raw, qty=None, unit=None, fun=None, each=each)


def find_dose_tokens(text: str) -> list[tuple[int, int, str]]:
    """text 안의 용량 토큰 (start, end, 문자열) 목록."""
    return [(m.start(), m.end(), m.group(0)) for m in _DOSE_TOKEN_RE.finditer(text)]
