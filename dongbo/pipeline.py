"""전체 빌드 파이프라인: XML+온톨로지 → SQLite + 미매칭/문맵 산출물."""
from __future__ import annotations

import re
import sqlite3
from collections import Counter
from dataclasses import dataclass, field

from . import config
from .herbs import parse_herbs
from .hwpml import RawPrescription, parse_prescriptions
from .ontology import Ontology
from .symptoms import extract_symptoms
from .wonmun import WonmunLocator

_SLUG_RE = re.compile(r"[^가-힣A-Za-z0-9㐀-䶿一-鿿豈-﫿]+")
_REF_TARGET_RE = re.compile(r"(?:即|一名|見|與)\s*([가-힣]{2,10}|[㐀-䶿一-鿿]{2,12})")


@dataclass
class BuildStats:
    n_prescriptions: int = 0
    n_with_herbs: int = 0
    n_reference: int = 0
    n_dup_name: int = 0
    n_herb_rows: int = 0
    n_symptom_rows: int = 0
    n_link_rows: int = 0
    herb_vocab: int = 0
    symptom_vocab: int = 0
    herb_coverage: float = 0.0
    symptom_coverage: float = 0.0
    md_location_hits: int = 0
    n_negated_symptoms: int = 0
    unmatched_herb_frag: int = 0
    unmatched_distinct: int = 0
    unresolved_manual: list = field(default_factory=list)
    corpus_only_ids: list = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _slug(s: str, limit: int = 16) -> str:
    s = _SLUG_RE.sub("", s or "")
    return s[:limit] or "x"


def _make_id(rec: RawPrescription, used: set[str]) -> str:
    base = f"{_slug(rec.name_ko, 20)}__{_slug(rec.mun, 6)}_{_slug(rec.jeung, 14)}"
    pid = base
    k = 2
    while pid in used:
        pid = f"{base}#{k}"
        k += 1
    used.add(pid)
    return pid


def build(db_path=config.SQLITE_PATH) -> BuildStats:
    onto = Ontology.load()
    herb_lex = onto.herb_lex
    sym_lex = onto.symptom_lex
    locator = WonmunLocator.load()
    recs = parse_prescriptions()

    st = BuildStats(n_prescriptions=len(recs))
    st.unresolved_manual = list(onto.unresolved_manual)
    st.corpus_only_ids = sorted(onto.corpus_only_ids)

    names = Counter(r.name_ko for r in recs)
    st.n_dup_name = sum(1 for v in names.values() if v > 1)

    used_ids: set[str] = set()
    prescriptions: list[tuple] = []
    herb_rows: list[tuple] = []
    symptom_rows: list[tuple] = []
    link_rows: list[tuple] = []
    unmatched_ctr: Counter = Counter()
    herb_vocab: set[str] = set()
    sym_vocab: set[str] = set()

    herb_tokens_total = 0
    herb_tokens_unmatched = 0
    sym_hit_prescriptions = 0

    for rec in recs:
        pid = _make_id(rec, used_ids)
        ph = parse_herbs(rec.indication_and_herbs, herb_lex)
        indication = ph.indication_text or rec.indication_and_herbs

        # ---- 용량 정규화 ----
        weighable = [h for h in ph.herbs if h.dose and h.dose.weighable]
        total_fun = sum(h.dose.fun for h in weighable) or 0.0
        n_h = len(ph.herbs)
        for h in ph.herbs:
            herb_vocab.add(h.herb_id)
            fun = h.dose.fun if (h.dose and h.dose.weighable) else None
            unit = h.dose.unit if h.dose else None
            dose_text = h.dose.raw if h.dose else None
            if ph.equal_dose or fun is None or total_fun <= 0:
                ratio = 1.0 / n_h if n_h else 0.0
            else:
                ratio = fun / total_fun
            herb_rows.append((pid, h.herb_id, h.surface, h.susi, dose_text, fun, unit, round(ratio, 6)))
        st.n_herb_rows += n_h
        herb_tokens_total += n_h
        herb_tokens_unmatched += len(ph.unmatched)
        for u in ph.unmatched:
            unmatched_ctr[u] += 1

        # ---- 병증/변증 ----
        sym = extract_symptoms(indication, rec.jeung, rec.mun, sym_lex)
        if sym:
            sym_hit_prescriptions += 1
        for s in sym:
            sym_vocab.add(s.term_id)
            grp = onto.nodes[s.term_id].group if s.term_id in onto.nodes else "?"
            symptom_rows.append((pid, s.term_id, s.surface, grp, s.source, int(s.negated)))
        st.n_symptom_rows += len(sym)
        st.n_negated_symptoms += sum(1 for s in sym if s.negated)
        # 門급 상위 피처: 챕터명 자체를 저가중 term 으로 (咳嗽 등 門급 검색어 지원)
        if rec.mun:
            mun_term = f"門:{rec.mun}"
            sym_vocab.add(mun_term)
            symptom_rows.append((pid, mun_term, rec.mun, "門", "mun_chapter", 0))
            st.n_symptom_rows += 1

        # ---- 참조 링크 ----
        is_ref = rec.is_reference_like or (n_h == 0 and bool(_REF_TARGET_RE.search(rec.raw_body)))
        if is_ref:
            st.n_reference += 1
            m = _REF_TARGET_RE.search(rec.raw_body)
            if m:
                link_rows.append((pid, m.group(1), _rel(rec.raw_body)))
        for note in rec.notes:
            m = re.search(r"一名\s*([가-힣㐀-䶿一-鿿]{2,12})", note)
            if m:
                link_rows.append((pid, m.group(1), "一名"))

        if n_h:
            st.n_with_herbs += 1

        # ---- 원문 위치 ----
        trail, line = locator.locate(rec.mun, rec.jeung)
        if line:
            st.md_location_hits += 1

        prescriptions.append((
            pid, rec.name_ko, rec.name_hanja, rec.mun, rec.jeung,
            indication.strip(), rec.prep_method, rec.source_ref,
            trail, line, rec.idx, 1 if is_ref else 0,
            " | ".join(rec.notes) if rec.notes else None,
        ))

    st.n_link_rows = len(link_rows)
    st.herb_vocab = len(herb_vocab)
    st.symptom_vocab = len(sym_vocab)
    st.herb_coverage = round(st.n_with_herbs / st.n_prescriptions, 4) if st.n_prescriptions else 0.0
    st.symptom_coverage = round(sym_hit_prescriptions / st.n_prescriptions, 4) if st.n_prescriptions else 0.0
    st.unmatched_herb_frag = herb_tokens_unmatched
    st.unmatched_distinct = len(unmatched_ctr)

    _write_db(db_path, prescriptions, herb_rows, symptom_rows, link_rows)
    _write_herb_meta(db_path, onto, herb_vocab)
    _write_unmatched_md(unmatched_ctr, onto)
    _write_mun_map(recs, locator)
    return st


def _write_herb_meta(db_path, onto, herb_vocab: set[str]):
    from .herb_meta import build_herb_meta
    meta = build_herb_meta(onto)
    con = sqlite3.connect(db_path)
    con.execute(
        "CREATE TABLE herb_meta(herb_id TEXT PRIMARY KEY, hanja TEXT, name_ko TEXT, "
        "aka TEXT, origin TEXT, category TEXT, source TEXT)"
    )
    rows = []
    for hid in sorted(herb_vocab):
        m = meta.get(hid, {})
        rows.append((hid, m.get("hanja", ""), m.get("name_ko", hid), m.get("aka", ""),
                     m.get("origin", ""), m.get("category", ""), m.get("source", "unknown")))
    con.executemany("INSERT INTO herb_meta VALUES (?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()


def _rel(body: str) -> str:
    if "一名" in body:
        return "一名"
    if "與" in body and "同" in body:
        return "與_同"
    if "見" in body:
        return "見"
    return "即"


def _write_db(path, prescriptions, herb_rows, symptom_rows, link_rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(path)
    con.executescript(
        """
        CREATE TABLE prescriptions(
            id TEXT PRIMARY KEY, name_ko TEXT, name_hanja TEXT,
            mun TEXT, jeung TEXT, indication_text TEXT, prep_method TEXT,
            source_ref TEXT, source_location TEXT, source_md_line INTEGER,
            source_xml_index INTEGER, is_reference INTEGER, notes TEXT
        );
        CREATE TABLE prescription_herbs(
            presc_id TEXT, herb_id TEXT, surface TEXT, susi TEXT,
            dose_text TEXT, dose_value REAL, dose_unit TEXT, dose_ratio REAL,
            FOREIGN KEY(presc_id) REFERENCES prescriptions(id)
        );
        CREATE TABLE prescription_symptoms(
            presc_id TEXT, term_id TEXT, surface TEXT, term_group TEXT, source TEXT,
            negated INTEGER DEFAULT 0,
            FOREIGN KEY(presc_id) REFERENCES prescriptions(id)
        );
        CREATE TABLE links(from_id TEXT, to_ref TEXT, relation TEXT);
        CREATE INDEX ix_h_presc ON prescription_herbs(presc_id);
        CREATE INDEX ix_h_herb  ON prescription_herbs(herb_id);
        CREATE INDEX ix_s_presc ON prescription_symptoms(presc_id);
        CREATE INDEX ix_s_term  ON prescription_symptoms(term_id);
        CREATE INDEX ix_p_name  ON prescriptions(name_ko);
        """
    )
    con.executemany("INSERT INTO prescriptions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", prescriptions)
    con.executemany("INSERT INTO prescription_herbs VALUES (?,?,?,?,?,?,?,?)", herb_rows)
    con.executemany("INSERT INTO prescription_symptoms VALUES (?,?,?,?,?,?)", symptom_rows)
    con.executemany("INSERT INTO links VALUES (?,?,?)", link_rows)
    con.commit()
    con.close()


def _write_unmatched_md(ctr: Counter, onto: Ontology):
    total = sum(ctr.values())
    actionable = [(t, n) for t, n in ctr.most_common() if len(t) >= 2 and n >= 3]
    noise = total - sum(n for _, n in actionable)
    lines = [
        "# 미매칭 약재 토큰 — 사람 보정용",
        "",
        f"- 미매칭 조각 총 **{total}** 개 중, 보정 가치가 있는 2글자+ · 빈도 3+ 만 아래 표에 표시.",
        f"- 나머지 **{noise}** 개는 1글자 파편(色·尾·仁 등)·접속/조제 잔재로 무시 가능.",
        "- 체크 후 `dongbo/ontology.py` 의 `_MANUAL_HERB_ALIAS`(온톨로지 노드 존재) 또는",
        "  `_CORPUS_ONLY_HERBS`(온톨로지 결손) 에 반영 → `dongbo build` 재실행.",
        "",
        "| ✔ | 빈도 | 토큰 | 길이 | 추정 후보(본초) |",
        "|---|-----:|------|-----:|----------------|",
    ]
    for tok, n in actionable:
        sug = onto.suggest(tok, "본초", 3) if len(tok) <= 5 else []
        sug_s = ", ".join(f"{i}({w})" for i, w in sug) if sug else ""
        lines.append(f"| [ ] | {n} | `{tok}` | {len(tok)} | {sug_s} |")
    config.UNMATCHED_MD_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_mun_map(recs, locator: WonmunLocator):
    xml_muns = Counter(r.mun for r in recs)
    # MD 門: 빈 문자열 제외, 공백 제거한 정규형으로 (원형, 정규형) 유지
    md_muns = sorted({h.mun for h in locator.headings if h.mun})
    md_norm = {m: m.replace(" ", "") for m in md_muns}
    # 편(pyeon) 라벨도 참고 (탕액편/침구편 門)
    rows = ["xml_mun,count,md_mun,match,note"]
    for mun, cnt in sorted(xml_muns.items(), key=lambda x: -x[1]):
        mn = (mun or "").replace(" ", "")
        best, kind = "", "none"
        # 1) 정규형 완전일치
        for orig, norm in md_norm.items():
            if mn and mn == norm:
                best, kind = orig, "exact"
                break
        # 2) 포함관계 (XML 축약 門 ⊂ MD 전체 門, 또는 그 반대)
        cands: list[str] = []
        if not best:
            cands = [o for o, nz in md_norm.items() if mn and (mn in nz or nz in mn)]
            if cands:
                best = min(cands, key=len)
                kind = "substr"
        note = "/".join(c for c in cands if c != best) if kind == "substr" else ""
        rows.append(f"{mun},{cnt},{best},{kind},{note}")
    config.MUN_MAP_PATH.write_text("\n".join(rows) + "\n", encoding="utf-8")
