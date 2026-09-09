"""최소 REST API (FastAPI). 실행: `uvicorn dongbo.api:app --reload`."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from .search import Store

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
    k: int = 10


class SymptomQuery(BaseModel):
    symptoms: list[str]
    k: int = 10


@app.get("/prescription/{ident}")
def get_prescription(ident: str):
    d = store().get_prescription(ident)
    if d is None:
        raise HTTPException(404, "not found")
    return d


@app.post("/search/by_symptoms")
def search_by_symptoms(q: SymptomQuery):
    hits, unresolved, terms = store().by_symptoms(q.symptoms, k=q.k)
    return {"query_terms": list(terms), "unresolved": unresolved,
            "hits": [h.__dict__ for h in hits]}


@app.post("/search/by_herbs")
def search_by_herbs(q: HerbQuery):
    hits, unresolved, terms = store().by_herbs(q.herbs, weights=q.weights, k=q.k)
    return {"query_terms": list(terms), "unresolved": unresolved,
            "hits": [h.__dict__ for h in hits]}


@app.get("/similar/{ident}")
def similar(ident: str, space: str = Query("herbs"), k: int = 10):
    return {"hits": [h.__dict__ for h in store().similar_to(ident, space=space, k=k)]}


@app.get("/stats")
def stats():
    return store().stats()


@app.get("/herb/{token}")
def herb(token: str):
    d = store().herb_info(token)
    if d is None:
        raise HTTPException(404, "not found")
    return d


@app.get("/unmatched")
def unmatched():
    from .config import UNMATCHED_MD_PATH
    if not UNMATCHED_MD_PATH.exists():
        raise HTTPException(404, "run build first")
    return {"markdown": UNMATCHED_MD_PATH.read_text(encoding="utf-8")}
