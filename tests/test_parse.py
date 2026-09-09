from dongbo.hwpml import parse_prescriptions
from dongbo.normalize import fold, strip_tags
from dongbo.ontology import Ontology
from dongbo.herbs import parse_herbs
from dongbo.symptoms import extract_symptoms


def test_normalize():
    assert strip_tags("가감<TAB/>감로<FWSPACE/>음") == "가감감로음"
    assert fold("﻿黃芩") == fold("黄芩")
    assert fold("熟地黃") == fold("熟地黄")


def test_parse_count_and_structure():
    recs = parse_prescriptions()
    assert 3900 <= len(recs) <= 4020
    first = recs[0]
    assert first.name_ko == "가감감로음"
    assert first.name_hanja == "加減甘露飮"
    assert first.mun == "口舌" and first.jeung == "口臭"
    assert "治胃熱" in first.indication_and_herbs
    assert first.prep_method.startswith("右")


def test_herb_parse_known_formula():
    onto = Ontology.load()
    recs = {r.name_ko: r for r in parse_prescriptions()}
    r = recs["가감감로음"]
    res = parse_herbs(r.indication_and_herbs, onto.herb_lex)
    ids = {h.herb_id for h in res.herbs}
    assert {"숙지황", "천문동", "황금", "감초", "서각"} <= ids
    assert res.indication_text.startswith("治")
    # 犀角 三錢 = 30분
    seogak = [h for h in res.herbs if h.herb_id == "서각"][0]
    assert seogak.dose and seogak.dose.fun == 30.0


def test_symptom_extract():
    onto = Ontology.load()
    hits = extract_symptoms("治胃熱口臭口瘡牙宣", "口臭", "口舌", onto.symptom_lex)
    surfaces = {h.surface for h in hits}
    assert "胃熱" in surfaces
    assert all(not h.negated for h in hits)


def test_symptom_negation():
    onto = Ontology.load()
    # '無難産之患' → 난산은 부정 문맥
    hits = extract_symptoms("則縮胎易産自無難産之患", "瘦胎令易産", "婦人", onto.symptom_lex)
    nan = [h for h in hits if h.surface == "難産"]
    assert nan and nan[0].negated is True


def test_manual_alias_resolves():
    onto = Ontology.load()
    lex = onto.herb_lex
    assert lex.hanja.get(fold("黄栢")) == "황백"
    assert lex.hanja.get(fold("南星")) == "천남성"
    # 코퍼스 전용 약재
    assert lex.hanja.get(fold("杜冲")) == "두충"


def test_saengjihwang_split():
    """生地黃(청열양혈)은 熟地黃/地黃과 별개 term 으로 분리."""
    lex = Ontology.load().herb_lex
    assert lex.hanja.get(fold("生地黃")) == "생지황"
    assert lex.hanja.get(fold("熟地黃")) == "숙지황"
    assert lex.hanja.get(fold("地黃")) == "지황"
