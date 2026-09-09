"""검색 API 코어: 처방 조회 / 병증→처방 / 약재→처방 + 참조 링크."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from . import config
from .normalize import fold
from .ontology import Ontology
from .vector import Space


@dataclass
class Hit:
    presc_id: str
    score: float
    name_ko: str
    name_hanja: str | None
    mun: str
    jeung: str


class Store:
    def __init__(self, db_path=config.SQLITE_PATH):
        self.con = sqlite3.connect(db_path)
        self.con.row_factory = sqlite3.Row
        self.herb = Space.load("herbs", config.HERB_MATRIX_PATH, config.VOCAB_HERBS_PATH)
        self.sym = Space.load("symptoms", config.SYMPTOM_MATRIX_PATH, config.VOCAB_SYMPTOMS_PATH)
        self._onto: Ontology | None = None

    # ---- 이름/한자 → term_id 해석 ----
    @property
    def onto(self) -> Ontology:
        if self._onto is None:
            self._onto = Ontology.load()
        return self._onto

    def resolve_herb(self, token: str) -> str | None:
        t = fold(token).strip()
        if t in self.herb.index_of:
            return t
        lex = self.onto.herb_lex
        if t in lex.hanja:
            return lex.hanja[t]
        if t in lex.hangul:
            return lex.hangul[t]
        # 부분 스캔
        m = lex.match_at(t, 0)
        return m[0] if m else None

    def resolve_symptom(self, token: str) -> str | None:
        t = fold(token).strip()
        if t in self.sym.index_of:
            return t
        lex = self.onto.symptom_lex
        for d in (lex.hanja, lex.hangul):
            if t in d and d[t] in self.sym.index_of:
                return d[t]
        m = lex.match_at(t, 0)
        return m[0] if m and m[0] in self.sym.index_of else None

    def expand_symptom(self, token: str, limit: int = 12) -> list[str]:
        """직접 해석 실패 시: 門급 상위어를 하위 vocab term 집합으로 확장.

        예) '咳嗽' → 건해수·소장해·... , '喘' → 담천·효천·천촉·...
        """
        direct = self.resolve_symptom(token)
        if direct:
            return [direct]
        t = fold(token).strip()
        if not t:
            return []
        # 門급 상위어: 챕터 피처로 매핑 (+ 하위 vocab term 확장을 병행)
        chapter = f"門:{t}"
        onto = self.onto
        head = [chapter] if chapter in self.sym.index_of else []
        cands: list[tuple[str, int]] = []
        for tid in self.sym.index_of:
            node = onto.nodes.get(tid)
            als = node.aliases if node else (tid,)
            if any(t in fold(a) for a in als) or t in fold(tid):
                cands.append((tid, node.count if node else 0))
        cands.sort(key=lambda x: -x[1])
        return head + [c[0] for c in cands[:limit] if c[0] not in head]

    # ---- 검색 ----
    def by_herbs(self, tokens, weights=None, k=10) -> list[Hit]:
        weights = weights or {}
        q: dict[str, float] = {}
        unresolved = []
        for tok in tokens:
            hid = self.resolve_herb(tok)
            if hid:
                q[hid] = q.get(hid, 0.0) + float(weights.get(tok, 1.0))
            else:
                unresolved.append(tok)
        qv = self.herb.query_vector(q)
        hits = self.herb.search(qv, k)
        return self._to_hits(hits), unresolved, q

    def by_symptoms(self, tokens, k=10) -> list[Hit]:
        q: dict[str, float] = {}
        unresolved = []
        for tok in tokens:
            ids = self.expand_symptom(tok)
            if not ids:
                unresolved.append(tok)
                continue
            w = 1.0 / len(ids) ** 0.5 if len(ids) > 1 else 1.0
            for tid in ids:
                q[tid] = max(q.get(tid, 0.0), w)
        qv = self.sym.query_vector(q)
        hits = self.sym.search(qv, k)
        return self._to_hits(hits), unresolved, q

    def _resolve_presc_id(self, ident: str) -> str | None:
        if any(r == ident for r in self.herb.row_ids):
            return ident
        row = self.con.execute(
            "SELECT id FROM prescriptions WHERE id=? OR name_ko=? ORDER BY is_reference LIMIT 1",
            (ident, ident)).fetchone()
        return row["id"] if row else None

    def similar_to(self, ident: str, space: str = "herbs", k=10) -> list[Hit]:
        sp = self.herb if space == "herbs" else self.sym
        presc_id = self._resolve_presc_id(ident)
        try:
            i = sp.row_ids.index(presc_id)
        except ValueError:
            return []
        qv = sp.matrix[i]
        return self._to_hits(sp.search(qv, k + 1, exclude={i}))[:k]

    # ---- 처방 상세 ----
    def get_prescription(self, ident: str) -> dict | None:
        row = self.con.execute("SELECT * FROM prescriptions WHERE id=?", (ident,)).fetchone()
        if row is None:
            row = self.con.execute(
                "SELECT * FROM prescriptions WHERE name_ko=? ORDER BY is_reference LIMIT 1",
                (ident,)).fetchone()
        if row is None:
            return None
        pid = row["id"]
        herbs = [dict(r) for r in self.con.execute(
            "SELECT h.herb_id, h.surface, h.susi, h.dose_text, h.dose_value, h.dose_unit, "
            "h.dose_ratio, m.hanja, m.aka, m.origin, m.category, m.source AS meta_source "
            "FROM prescription_herbs h LEFT JOIN herb_meta m ON m.herb_id = h.herb_id "
            "WHERE h.presc_id=? ORDER BY h.dose_ratio DESC", (pid,))]
        syms = [dict(r) for r in self.con.execute(
            "SELECT term_id, surface, term_group, source, negated "
            "FROM prescription_symptoms WHERE presc_id=?", (pid,))]
        links = [dict(r) for r in self.con.execute(
            "SELECT to_ref, relation FROM links WHERE from_id=?", (pid,))]
        # 역링크(이 처방을 가리키는 것들)
        back = [dict(r) for r in self.con.execute(
            "SELECT from_id, relation FROM links WHERE to_ref=? OR to_ref=?",
            (row["name_ko"], row["name_hanja"] or "\x00"))]
        d = dict(row)
        d.update(herbs=herbs, symptoms=syms, links=links, backlinks=back)
        return d

    def _to_hits(self, pairs) -> list[Hit]:
        out = []
        for pid, sc in pairs:
            r = self.con.execute(
                "SELECT name_ko,name_hanja,mun,jeung FROM prescriptions WHERE id=?", (pid,)).fetchone()
            if r:
                out.append(Hit(pid, round(sc, 4), r["name_ko"], r["name_hanja"], r["mun"], r["jeung"]))
        return out

    def herb_info(self, token: str) -> dict | None:
        hid = self.resolve_herb(token) or token
        r = self.con.execute("SELECT * FROM herb_meta WHERE herb_id=?", (hid,)).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["n_prescriptions"] = self.con.execute(
            "SELECT COUNT(DISTINCT presc_id) FROM prescription_herbs WHERE herb_id=?", (hid,)
        ).fetchone()[0]
        return d

    def stats(self) -> dict:
        c = self.con.execute
        return {
            "prescriptions": c("SELECT COUNT(*) FROM prescriptions").fetchone()[0],
            "with_herbs": c("SELECT COUNT(DISTINCT presc_id) FROM prescription_herbs").fetchone()[0],
            "reference": c("SELECT COUNT(*) FROM prescriptions WHERE is_reference=1").fetchone()[0],
            "herb_vocab": len(self.herb.vocab),
            "symptom_vocab": len(self.sym.vocab),
            "herb_rows": c("SELECT COUNT(*) FROM prescription_herbs").fetchone()[0],
            "symptom_rows": c("SELECT COUNT(*) FROM prescription_symptoms").fetchone()[0],
            "links": c("SELECT COUNT(*) FROM links").fetchone()[0],
        }
