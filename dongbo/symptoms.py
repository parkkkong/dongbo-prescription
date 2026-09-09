"""병증·변증 피처 추출: 적응증 텍스트(治…) + 《門ː證》의 證 → term_id 리스트.

- 원본 계획 대비: 《門ː證》 헤더만으로는 부족(證 문자열의 31%만 온톨로지 일치).
  적응증 본문을 최장일치로 훑어 병증/변증 term 을 뽑는 것이 핵심.
"""
from __future__ import annotations

from dataclasses import dataclass

from .normalize import fold
from .ontology import Lexicon

# 적응증에서 자주 나오나 의미 없는 접두/접속 한자 (스킵)
_STOP = set("治主療及與并同兼者之也則此其一二二三通用宜服每右方加減卽即")


# 부정 선행자: 無/非/勿 은 거의 확실한 부정, 不 은 조건부(不X 자체가 병증이면 제외)
_STRONG_NEG = set("無无非勿罔")


@dataclass
class SymptomHit:
    term_id: str
    surface: str
    source: str      # 'indication' | 'jeung' | 'mun' | 'mun_chapter'
    negated: bool = False


def extract_symptoms(indication_text: str, jeung: str, mun: str, lex: Lexicon) -> list[SymptomHit]:
    hits: list[SymptomHit] = []
    seen: set[str] = set()

    def scan(text: str, src: str):
        text = fold(text or "")
        i, n = 0, len(text)
        while i < n:
            m = lex.match_at(text, i)
            if m:
                tid, L = m
                surf = text[i : i + L]
                if tid not in seen and not (L == 1 and surf in _STOP):
                    seen.add(tid)
                    hits.append(SymptomHit(
                        term_id=tid, surface=surf, source=src,
                        negated=_is_negated(text, i, lex),
                    ))
                i += L
            else:
                i += 1

    scan(jeung, "jeung")
    scan(indication_text, "indication")
    scan(mun, "mun")
    return hits


def _is_negated(text: str, i: int, lex: Lexicon) -> bool:
    """text[i:] 의 병증 term 이 부정 문맥인지."""
    if i == 0:
        return False
    prev = text[i - 1]
    if prev in _STRONG_NEG:
        return True
    if prev == "不":
        # '不' + term 첫 글자가 그 자체로 병증 term 이면 부정이 아니라 증상의 일부
        if lex.match_at(text, i - 1):
            return False
        return True
    return False
