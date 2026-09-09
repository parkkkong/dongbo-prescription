"""동의보감 원문 MD 헤딩 인덱스 — 처방의 원본 위치 참조용.

MD 에는 조문별 yaml 이 없고 3단계 헤딩(`## 卷 : 편` / `## 門` / `### 조문`)만 있다.
XML 의 《門ː證》 을 이 인덱스에 근사 매칭해 (편>門>조문) 경로 + 라인번호를 얻는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import WONMUN_MD_PATH
from .normalize import fold

_H_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$", re.M)


@dataclass
class Heading:
    line: int
    level: int
    title: str
    pyeon: str      # 편 (## 卷 : xxx / # xxx편)
    mun: str        # 門 (직전 상위 ##)


def build_index(path=WONMUN_MD_PATH) -> list[Heading]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    # 라인번호 계산용
    starts = [0]
    for m in re.finditer("\n", text):
        starts.append(m.end())

    def lineno(pos: int) -> int:
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= pos:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    out: list[Heading] = []
    pyeon = mun = ""
    for m in _H_RE.finditer(text):
        level = len(m.group(1))
        title = fold(m.group(2)).strip()
        if not title:
            continue
        if level <= 2 and ("卷" in title or title.endswith("편") or title.endswith("篇")):
            pyeon = title.replace("卷", "").replace(":", "").replace("：", "").strip()
            mun = ""
        elif level == 2:
            mun = title
        elif level == 3:
            out.append(Heading(line=lineno(m.start()), level=3, title=title, pyeon=pyeon, mun=mun))
        if level == 2 and not ("卷" in title):
            mun = title
    return out


class WonmunLocator:
    def __init__(self, headings: list[Heading]):
        self.headings = headings
        self._by_title: dict[str, Heading] = {}
        for h in headings:
            self._by_title.setdefault(h.title, h)

    @classmethod
    def load(cls) -> "WonmunLocator":
        return cls(build_index())

    def locate(self, mun: str, jeung: str) -> tuple[str | None, int | None]:
        """(편>門>조문 경로, 라인번호) 근사. 실패 시 (None, None)."""
        if not self.headings:
            return None, None
        jz = fold(jeung).strip()
        mz = fold(mun).strip()
        # 1) 조문 제목 완전일치
        h = self._by_title.get(jz)
        if h:
            return self._trail(h), h.line
        # 2) 조문 제목이 證 을 포함 / 證 이 조문 제목을 포함, 같은 門 우선
        best = None
        for h in self.headings:
            if jz and (jz in h.title or h.title in jz):
                score = len(set(jz) & set(h.title))
                if mz and mz in h.mun:
                    score += 5
                if best is None or score > best[0]:
                    best = (score, h)
        if best:
            return self._trail(best[1]), best[1].line
        return None, None

    @staticmethod
    def _trail(h: Heading) -> str:
        parts = [p for p in (h.pyeon, h.mun, h.title) if p]
        return " > ".join(parts)
