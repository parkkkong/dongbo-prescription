"""회귀 평가: 각 처방을 자기 피처로 재검색했을 때의 self-rank.

- 병증 공간: 처방의 병증 term 으로 by_symptoms → 자기 순위 분포 (진짜 신호).
- 약재 공간: 처방의 약재 term 으로 검색 → self 가 1위여야 함 (인덱스 sanity).
"""
from __future__ import annotations

import random
import sqlite3

import numpy as np

from . import config
from .vector import Space


def _rank_of(space: Space, row_i: int, qvec: np.ndarray) -> int:
    scores = space.matrix @ qvec
    # 동점 보정: 자기 점수보다 큰 것 개수 + 1
    return int(np.sum(scores > scores[row_i] + 1e-9)) + 1


def self_rank_eval(sample: int = 0) -> dict:
    con = sqlite3.connect(config.SQLITE_PATH)
    herb = Space.load("herbs", config.HERB_MATRIX_PATH, config.VOCAB_HERBS_PATH)
    sym = Space.load("symptoms", config.SYMPTOM_MATRIX_PATH, config.VOCAB_SYMPTOMS_PATH)
    row_of_h = {p: i for i, p in enumerate(herb.row_ids)}
    row_of_s = {p: i for i, p in enumerate(sym.row_ids)}

    # presc_id -> term 집합
    h_terms: dict[str, list[str]] = {}
    for pid, hid in con.execute("SELECT presc_id, herb_id FROM prescription_herbs"):
        h_terms.setdefault(pid, []).append(hid)
    s_terms: dict[str, list[str]] = {}
    for pid, tid, src in con.execute(
            "SELECT presc_id, term_id, source FROM prescription_symptoms WHERE negated=0"):
        s_terms.setdefault(pid, []).append(tid)
    con.close()

    def run(space: Space, row_of: dict, terms: dict, use_idf_only: bool) -> dict:
        ids = list(row_of)
        if sample and sample < len(ids):
            ids = random.Random(0).sample(ids, sample)
        ranks = []
        for pid in ids:
            ts = terms.get(pid)
            if not ts:
                continue
            i = row_of[pid]
            w = {t: 1.0 for t in ts}
            qv = space.query_vector(w)
            if not qv.any():
                continue
            ranks.append(_rank_of(space, i, qv))
        if not ranks:
            return {"n": 0}
        r = np.array(ranks)
        return {
            "n": len(r),
            "recall@1": round(float(np.mean(r <= 1)), 4),
            "recall@5": round(float(np.mean(r <= 5)), 4),
            "recall@10": round(float(np.mean(r <= 10)), 4),
            "mrr": round(float(np.mean(1.0 / r)), 4),
            "median_rank": int(np.median(r)),
            "mean_rank": round(float(np.mean(r)), 1),
        }

    return {
        "symptom_self_rank": run(sym, row_of_s, s_terms, True),
        "herb_self_rank_sanity": run(herb, row_of_h, h_terms, False),
    }
