from dongbo.search import Store


def test_stats(built):
    s = Store().stats()
    assert s["prescriptions"] >= 3900
    assert s["with_herbs"] / s["prescriptions"] >= 0.85     # 약재 커버리지 85%+
    assert s["herb_vocab"] >= 400 and s["symptom_vocab"] >= 800


def test_by_herbs_sabmul(built):
    """四物湯 구성(當歸·川芎·白芍藥·熟地黃) → 사물탕이 1위."""
    hits, unresolved, terms = Store().by_herbs(["當歸", "川芎", "白芍藥", "熟地黃"], k=5)
    assert not unresolved
    assert hits[0].name_ko == "사물탕"
    assert hits[0].score > 0.9


def test_by_symptoms_headache(built):
    hits, unresolved, terms = Store().by_symptoms(["頭痛", "眩暈"], k=10)
    assert len(hits) == 10
    # 상위 결과 다수가 頭門
    assert sum(1 for h in hits[:5] if h.mun == "頭") >= 3


def test_by_symptoms_chapter_level(built):
    """門급 검색어(咳嗽 자체)도 해석되어 해당 門 처방을 반환."""
    hits, unresolved, terms = Store().by_symptoms(["咳嗽"], k=10)
    assert not unresolved
    assert terms and any(t.startswith("門:") for t in terms)
    assert sum(1 for h in hits if h.mun == "咳嗽") >= 8


def test_get_prescription_roundtrip(built):
    d = Store().get_prescription("자음강화탕")
    assert d is not None
    assert d["name_hanja"] == "滋陰降火湯"
    assert len(d["herbs"]) >= 8
    assert abs(sum(h["dose_ratio"] for h in d["herbs"]) - 1.0) < 0.02  # ratio 합 ≈ 1


def test_reference_excluded_from_vectors(built):
    st = Store()
    assert "reference" in st.stats()
    # 참조 처방은 herb space row 에 없음
    ref_ids = [r[0] for r in st.con.execute(
        "SELECT id FROM prescriptions WHERE is_reference=1 LIMIT 20")]
    for rid in ref_ids:
        assert rid not in set(st.herb.row_ids)


def test_similar(built):
    hits = Store().similar_to("사물탕", space="herbs", k=5)
    assert hits and hits[0].name_ko != "사물탕"


def test_herb_meta(built):
    s = Store()
    d = s.herb_info("蓬朮")          # 합성 약재
    assert d["herb_id"] == "봉출" and d["source"] == "synthetic"
    assert "Curcuma" in d["origin"] and d["category"]
    o = s.herb_info("當歸")          # 온톨로지 약재
    assert o["hanja"] and o["source"] == "ontology" and o["n_prescriptions"] > 10
