"""약재열 파싱: (적응증 prefix 분리) → 최장일치 토크나이즈 → (herb_id, susi, dose)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .ontology import Lexicon
from .units import Dose, parse_dose

# 수치(修治) 관련 글자 — herb 사이에 끼면 인접 herb 의 susi 원문으로 흡수
_SUSI_CHARS = set(
    "炮炒灸炙煨製焙煅煆硏研末爲为細切剉洗泡浸酒醋鹽童便薑汁蜜水飛去皮尖毛心"
    "節核蘆頭生熟乾濕煮蒸曬晒微溫温湯漬培血麩土麪面纸紙裹另每服取用日和入"
)
_NUM_CHARS = set("零一二三四五六七八九十百千半")
# 접속/조제 잔재 — 미매칭 기록 대신 조용히 스킵
_SKIP_CHARS = set("并同煎丸貼作去右者之其此下上如令服每次隨用取和入片許量色燒灰另方見等份")
# 균등 배분 / 미량 표시
_EQUAL_RE = re.compile(r"各等分|等分|等份")
_MARKER_STRIP_RE = re.compile(r"各等分|等分|等份|各少許|少許|少量|適量|隨意")
# 조제 관용구 — 약재열에 새어든 경우 제거 (약재/용량 아님)
_PREP_STRIP_RE = re.compile(
    r"燒存性|存性|如梧子大|梧子大空心|梧子大|梧桐子大|彈子大|櫻桃大|芡實大|菉豆大|黍米大"
    r"|泥固濟|鹽泥固濟|慢火|文武火|微火|烟盡|煙盡|候冷|放冷|不拘時|食後|食前|空心|臨臥"
    r"|溫酒調下|米飮下|白湯下|生薑湯下|鹽湯下"
    r"|去翅足|去頭足|去皮臍|去蘆頭|去瓤|去核|去筋膜|無則|或加|或用|味也|神效|長流水|長流"
)


@dataclass
class ParsedHerb:
    herb_id: str
    surface: str
    susi: str = ""
    dose: Dose | None = None


@dataclass
class HerbParseResult:
    indication_text: str
    herbs: list[ParsedHerb] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)
    herb_region: str = ""
    equal_dose: bool = False     # '等分' → 모든 약재 균등


_DOSE_ANCHOR_RE = re.compile(
    r"各?(?:[零一二三四五六七八九十百千]+(?:斤|兩|錢|分|字|銖))+(?:[零一二三四五六七八九十百千]+)?半?"
    r"|各?[零一二三四五六七八九十百千]+(?:粒|箇|個|介|枚|片|條|握|匙|撮|抄|盞|杯|合|升|斗|束|枝|莖|節|顆|團|塊|朶)"
)


def _match_dose_at(text: str, i: int) -> tuple[str, int] | None:
    m = _DOSE_ANCHOR_RE.match(text, i)
    if not m or m.end() == i:
        return None
    return m.group(0), m.end() - i


def _is_hanja(ch: str) -> bool:
    return "㐀" <= ch <= "鿿" or "豈" <= ch <= "﫿"


def _first_herb_pos(text: str, lex: Lexicon) -> int:
    n = len(text)
    for i in range(n):
        m = lex.match_at(text, i)
        if not m or m[1] < 2:
            continue
        j = i + m[1]
        end = min(n, j + 14)
        k = j
        while k < end:
            m2 = lex.match_at(text, k)
            if m2 and m2[1] >= 2:
                return i
            k += 1
        if re.match(r"各?[零一二三四五六七八九十百千]", text[j:]):
            return i
    return -1


def parse_herbs(indication_and_herbs: str, lex: Lexicon) -> HerbParseResult:
    text = indication_and_herbs
    start = _first_herb_pos(text, lex)
    if start < 0:
        return HerbParseResult(indication_text=text, herb_region="")

    indication = text[:start]
    region = text[start:]
    equal = bool(_EQUAL_RE.search(region))
    region = _MARKER_STRIP_RE.sub("", region)   # '等分'/'少許' 등은 플래그로만 취급
    region = _PREP_STRIP_RE.sub("", region)     # 조제 관용구 제거
    res = HerbParseResult(indication_text=indication, herb_region=region)
    res.equal_dose = equal

    herbs: list[ParsedHerb] = []
    pending: list[ParsedHerb] = []     # 아직 용량 미배정
    susi_buf: list[str] = []
    i, n = 0, len(region)

    while i < n:
        ch = region[i]

        # 1) 용량 토큰
        dm = _match_dose_at(region, i)
        if dm:
            tok, adv = dm
            dose = parse_dose(tok)
            for h in pending:
                h.dose = dose
            pending = []
            susi_buf.clear()
            i += adv
            continue

        # 2) 약재 (최장일치)
        hm = lex.match_at(region, i)
        if hm:
            hid, L = hm
            h = ParsedHerb(herb_id=hid, surface=region[i : i + L], susi="".join(susi_buf))
            susi_buf.clear()
            herbs.append(h)
            pending.append(h)
            i += L
            continue

        # 3) 수치 글자 → 직전 herb 에 흡수(있으면), 없으면 다음 herb 용 버퍼
        if ch in _SUSI_CHARS:
            if herbs and pending and herbs[-1] is pending[-1]:
                herbs[-1].susi += ch
            else:
                susi_buf.append(ch)
            i += 1
            continue

        # 4) 잔여 수사·접속/조제 잔재 → 조용히 스킵
        if ch in _NUM_CHARS or ch in _SKIP_CHARS:
            i += 1
            continue

        # 5) 그 외 한자 → 미매칭 (연속 묶기)
        if _is_hanja(ch):
            j = i + 1
            while j < n and _is_hanja(region[j]) and not lex.match_at(region, j) \
                    and region[j] not in _SUSI_CHARS and region[j] not in _NUM_CHARS \
                    and region[j] not in _SKIP_CHARS and not _match_dose_at(region, j):
                j += 1
            res.unmatched.append(region[i:j])
            i = j
            continue

        i += 1

    res.herbs = herbs
    return res
