from dongbo.units import parse_cn_number, parse_dose


def test_cn_number_basic():
    assert parse_cn_number("一") == 1
    assert parse_cn_number("十") == 10
    assert parse_cn_number("十一") == 11
    assert parse_cn_number("二十") == 20
    assert parse_cn_number("三十五") == 35
    assert parse_cn_number("一百") == 100
    assert parse_cn_number("半") == 0.5
    assert parse_cn_number("五半") == 5.5  # 수사 + 半 접미


def test_dose_weight_units():
    d = parse_dose("一兩")
    assert d.fun == 100.0 and d.unit == "兩" and d.weighable
    assert parse_dose("三錢").fun == 30.0
    assert parse_dose("五分").fun == 5.0
    assert parse_dose("一錢半").fun == 15.0
    assert parse_dose("二兩半").fun == 250.0


def test_dose_each_and_count():
    d = parse_dose("各一兩")
    assert d.each and d.fun == 100.0
    c = parse_dose("七粒")
    assert not c.weighable and c.unit == "粒" and c.qty == 7
