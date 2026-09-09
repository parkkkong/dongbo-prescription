"""처방 → 희소벡터(멀티핫 + IDF) → 행렬/FAISS 인덱스.

- 약재 공간: 값 = dose_ratio × IDF(herb)   (결정 §7-1, §7-2)
- 병증 공간: 값 = source_weight × IDF(term) (multi-hot 변형)
- 행 L2 정규화 → 내적 = 코사인.
"""
from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass

import numpy as np

from . import config

_SOURCE_WEIGHT = {"indication": 1.0, "jeung": 0.7, "mun": 0.5, "mun_chapter": 0.35}


@dataclass
class Space:
    name: str
    vocab: list[str]                 # index -> term_id
    index_of: dict[str, int]
    idf: np.ndarray                  # (V,)
    matrix: np.ndarray              # (N, V) float32, L2 정규화됨
    row_ids: list[str]              # index -> presc_id

    def save(self, mat_path, vocab_path, faiss_path):
        np.savez_compressed(mat_path, matrix=self.matrix, idf=self.idf)
        vocab_path.write_text(
            json.dumps({"name": self.name, "vocab": self.vocab, "row_ids": self.row_ids},
                       ensure_ascii=False),
            encoding="utf-8",
        )
        try:
            import faiss
            idx = faiss.IndexFlatIP(self.matrix.shape[1])
            idx.add(np.ascontiguousarray(self.matrix))
            faiss.write_index(idx, str(faiss_path))
        except Exception as e:  # noqa: BLE001  (faiss 없으면 numpy 폴백)
            print(f"[vector] faiss 저장 생략: {e}")

    @classmethod
    def load(cls, name, mat_path, vocab_path) -> "Space":
        z = np.load(mat_path)
        meta = json.loads(vocab_path.read_text(encoding="utf-8"))
        vocab = meta["vocab"]
        return cls(
            name=name,
            vocab=vocab,
            index_of={t: i for i, t in enumerate(vocab)},
            idf=z["idf"],
            matrix=z["matrix"],
            row_ids=meta["row_ids"],
        )

    def query_vector(self, weights: dict[str, float]) -> np.ndarray:
        v = np.zeros(len(self.vocab), dtype=np.float32)
        for term, w in weights.items():
            j = self.index_of.get(term)
            if j is not None:
                v[j] += w * self.idf[j]
        nrm = np.linalg.norm(v)
        return v / nrm if nrm else v

    def search(self, qvec: np.ndarray, k: int, exclude: set[int] | None = None):
        scores = self.matrix @ qvec
        if exclude:
            scores = scores.copy()
            for i in exclude:
                scores[i] = -1e9
        k = min(k, len(scores))
        top = np.argpartition(-scores, k - 1)[:k]
        top = top[np.argsort(-scores[top])]
        return [(self.row_ids[i], float(scores[i])) for i in top if scores[i] > -1e8]


def _idf(df: np.ndarray, n: int) -> np.ndarray:
    return np.log((n + 1.0) / (df + 1.0)) + 1.0


def build_spaces(db_path=config.SQLITE_PATH) -> tuple[Space, Space]:
    con = sqlite3.connect(db_path)
    pres = [r[0] for r in con.execute(
        "SELECT id FROM prescriptions WHERE is_reference=0 ORDER BY source_xml_index")]
    row_of = {pid: i for i, pid in enumerate(pres)}
    n = len(pres)

    # ---- 약재 공간 ----
    hv: list[str] = [r[0] for r in con.execute(
        "SELECT DISTINCT herb_id FROM prescription_herbs ORDER BY herb_id")]
    h_idx = {t: j for j, t in enumerate(hv)}
    H = np.zeros((n, len(hv)), dtype=np.float32)
    hdf = np.zeros(len(hv), dtype=np.float32)
    seen: set[tuple[int, int]] = set()
    for pid, hid, ratio in con.execute(
            "SELECT presc_id, herb_id, dose_ratio FROM prescription_herbs"):
        i = row_of.get(pid)
        j = h_idx.get(hid)
        if i is None or j is None:
            continue
        H[i, j] += float(ratio or 0.0)
        if (i, j) not in seen:
            seen.add((i, j))
            hdf[j] += 1
    h_idf = _idf(hdf, n)
    H *= h_idf[None, :]
    _l2(H)
    herb_space = Space("herbs", hv, h_idx, h_idf, H, pres)

    # ---- 병증 공간 ----
    sv: list[str] = [r[0] for r in con.execute(
        "SELECT DISTINCT term_id FROM prescription_symptoms ORDER BY term_id")]
    s_idx = {t: j for j, t in enumerate(sv)}
    S = np.zeros((n, len(sv)), dtype=np.float32)
    sdf = np.zeros(len(sv), dtype=np.float32)
    seen.clear()
    for pid, tid, src in con.execute(
            "SELECT presc_id, term_id, source FROM prescription_symptoms WHERE negated=0"):
        i = row_of.get(pid)
        j = s_idx.get(tid)
        if i is None or j is None:
            continue
        w = _SOURCE_WEIGHT.get(src, 0.6)
        S[i, j] = max(S[i, j], w)
        if (i, j) not in seen:
            seen.add((i, j))
            sdf[j] += 1
    s_idf = _idf(sdf, n)
    S *= s_idf[None, :]
    _l2(S)
    sym_space = Space("symptoms", sv, s_idx, s_idf, S, pres)

    con.close()
    return herb_space, sym_space


def _l2(m: np.ndarray) -> None:
    nrm = np.linalg.norm(m, axis=1, keepdims=True)
    nrm[nrm == 0] = 1.0
    m /= nrm


def build_and_save(db_path=config.SQLITE_PATH):
    herb, sym = build_spaces(db_path)
    herb.save(config.HERB_MATRIX_PATH, config.VOCAB_HERBS_PATH, config.HERB_FAISS_PATH)
    sym.save(config.SYMPTOM_MATRIX_PATH, config.VOCAB_SYMPTOMS_PATH, config.SYMPTOM_FAISS_PATH)
    return herb, sym
