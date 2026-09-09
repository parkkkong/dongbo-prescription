"""HWPML(동의보감_처방집_소팅.xml) → 처방 레코드 파싱.

구조(실측): 각 처방 = ``한글명[漢字名]<TAB/>《門ː證》◆<본문>``
본문 = ``治…적응증`` + ``약재열`` + ``右…조제법`` [+ ``○부가주석``] + ``.(출전)``
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .config import XML_PATH
from .normalize import fold, strip_tags

_CHAR_RE = re.compile(r"<CHAR>(.*?)</CHAR>", re.S)
_ENTRY_RE = re.compile(r"《([^》]+)》◆")
_NAME_RE = re.compile(r"([가-힣]{2,15})(?:\[([㐀-䶿一-鿿]{1,15})\])?\s*$")
_CITATION_RE = re.compile(r"\.\(([^)]{1,20})\)")
# fold() 이후 형태 기준: 卽→即. 참조/별칭/타문 지시 패턴.
_REF_PAT = re.compile(
    r"即.{0,14}(?:門|方|丹|湯|散|丸|飮).{0,4}也"
    r"|一名"
    r"|與.{1,12}同"
    r"|即.{1,12}也"
    r"|見.{1,8}(?:門|條)"
    r"|方見"
    r"|同上"
)


@dataclass
class RawPrescription:
    idx: int
    name_ko: str
    name_hanja: str | None
    mun: str
    jeung: str
    indication_and_herbs: str   # 治… + 약재열 (右 이전)
    prep_method: str            # 右…
    notes: list[str] = field(default_factory=list)   # ○ 이후 부가주석
    source_ref: str | None = None
    is_reference_like: bool = False
    raw_body: str = ""


def _load_full_text(path=XML_PATH) -> str:
    xml = path.read_text(encoding="utf-8")
    blob = "".join(_CHAR_RE.findall(xml))
    blob = strip_tags(blob)
    return fold(blob)


def parse_prescriptions(path=XML_PATH) -> list[RawPrescription]:
    text = _load_full_text(path)
    marks = list(_ENTRY_RE.finditer(text))
    out: list[RawPrescription] = []
    # 첫 처방의 이름은 텍스트 맨 앞 ~ 첫 《 사이
    name_region = text[: marks[0].start()] if marks else ""
    for k, m in enumerate(marks):
        mun_jeung = m.group(1)
        body_start = m.end()
        body_end = marks[k + 1].start() if k + 1 < len(marks) else len(text)
        segment = text[body_start:body_end]

        # segment 끝의 '다음 처방 이름'을 떼어내 다음 루프로 넘긴다
        next_name_region = ""
        if k + 1 < len(marks):
            nm = _NAME_RE.search(segment)
            if nm:
                next_name_region = nm.group(0)
                segment = segment[: nm.start()]

        name_ko, name_hanja = _split_name(name_region)
        rec = _build_record(k, name_ko, name_hanja, mun_jeung, segment.strip())
        out.append(rec)
        name_region = next_name_region
    return out


def _split_name(region: str) -> tuple[str, str | None]:
    region = re.sub(r"\d+", "", region).strip()
    m = _NAME_RE.search(region)
    if not m:
        return region[-12:].strip(), None
    return m.group(1), m.group(2)


def _build_record(idx, name_ko, name_hanja, mun_jeung, body) -> RawPrescription:
    if "ː" in mun_jeung:
        mun, jeung = mun_jeung.split("ː", 1)
    elif ":" in mun_jeung:
        mun, jeung = mun_jeung.split(":", 1)
    else:
        mun, jeung = mun_jeung, ""

    # ○ 부가주석 분리
    parts = body.split("○")
    main = parts[0].strip()
    notes = [p.strip() for p in parts[1:] if p.strip()]

    # 출전 인용 .(xxx) — main 의 마지막 것을 대표 출전으로
    cites = _CITATION_RE.findall(main)
    source_ref = cites[-1] if cites else None
    main = _CITATION_RE.sub("", main).strip().rstrip(".")

    # 右 기준으로 (적응증+약재) / 조제법 분리
    ri = main.find("右")
    if ri >= 0:
        indication_and_herbs = main[:ri].strip()
        prep_method = main[ri:].strip()
    else:
        indication_and_herbs = main
        prep_method = ""

    is_ref = bool(_REF_PAT.search(body)) and ri < 0

    return RawPrescription(
        idx=idx,
        name_ko=name_ko,
        name_hanja=name_hanja,
        mun=mun,
        jeung=jeung,
        indication_and_herbs=indication_and_herbs,
        prep_method=prep_method,
        notes=notes,
        source_ref=source_ref,
        is_reference_like=is_ref,
        raw_body=body,
    )
