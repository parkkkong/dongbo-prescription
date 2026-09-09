"""REST API + 정적 프론트엔드 서빙 (FastAPI).

실행: `dongbo serve`  또는  `uvicorn dongbo.api:app`
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .search import Store

WEB_DIR = Path(__file__).resolve().parent / "web"

app = FastAPI(title="동의보감 처방 벡터 DB", version="0.1.0")
_store: Store | None = None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


class HerbQuery(BaseModel):
    herbs: list[str]
    weights: dict[str, float] | None = None
    k: int = 12


class SymptomQuery(BaseModel):
    symptoms: list[str]
    k: int = 12


# ---------- 데이터 API ----------
@app.get("/api/tree")
def api_tree():
    return store().tree()


@app.get("/api/prescriptions")
def api_prescriptions(mun: str = "", jeung: str = "", q: str = "",
                      limit: int = 200, offset: int = 0):
    return store().list_prescriptions(mun, jeung, q, limit, offset)


@app.get("/api/suggest")
def api_suggest(q: str, kind: str = Query("prescription"), limit: int = 12):
    return store().suggest(q, kind, limit)


@app.get("/api/prescription/{ident}")
def api_prescription(ident: str):
    d = store().get_prescription(ident)
    if d is None:
        raise HTTPException(404, "not found")
    return d


@app.post("/api/search/by_symptoms")
def api_by_symptoms(q: SymptomQuery):
    hits, unresolved, terms = store().by_symptoms(q.symptoms, k=q.k)
    return {"query_terms": list(terms), "unresolved": unresolved,
            "hits": [h.__dict__ for h in hits]}


@app.post("/api/search/by_herbs")
def api_by_herbs(q: HerbQuery):
    hits, unresolved, terms = store().by_herbs(q.herbs, weights=q.weights, k=q.k)
    return {"query_terms": list(terms), "unresolved": unresolved,
            "hits": [h.__dict__ for h in hits]}


@app.get("/api/similar/{ident}")
def api_similar(ident: str, space: str = Query("herbs"), k: int = 12):
    return {"hits": [h.__dict__ for h in store().similar_to(ident, space=space, k=k)]}


@app.get("/api/herb/{token}")
def api_herb(token: str):
    d = store().herb_info(token)
    if d is None:
        raise HTTPException(404, "not found")
    return d


@app.get("/api/stats")
def api_stats():
    return store().stats()


@app.get("/api/eval")
def api_eval():
    from .evaluate import self_rank_eval
    return self_rank_eval()


@app.get("/api/wonmun")
def api_wonmun(line: int):
    from .wonmun import chunk_at
    ch = chunk_at(line)
    if ch is None:
        raise HTTPException(404, "원문 청크를 찾지 못했습니다")
    return ch


@app.get("/api/unmatched")
def api_unmatched():
    from .config import UNMATCHED_MD_PATH
    if not UNMATCHED_MD_PATH.exists():
        raise HTTPException(404, "run build first")
    return {"markdown": UNMATCHED_MD_PATH.read_text(encoding="utf-8")}


# ---------- 정적 프론트엔드 ----------
if (WEB_DIR / "styles.css").exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/", include_in_schema=False)
def index():
    idx = WEB_DIR / "index.html"
    if not idx.exists():
        return {"error": "frontend not built", "hint": "dongbo/web/index.html 없음"}
    return FileResponse(idx)
