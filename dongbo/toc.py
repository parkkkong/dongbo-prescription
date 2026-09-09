"""동의보감 원문 목차 순서 (내경 → 외형 → 잡병 → 탕액 → 침구).

트리 정렬의 기준. 門 명칭은 편 전체에서 고유하므로 한 줄 리스트로 순서를 준다.
"""
from __future__ import annotations

PYEON_ORDER = ["내경편", "외형편", "잡병편", "탕액편", "침구편", "기타"]

# 편별 門 정순 (동의보감 표준 목차)
_PYEON_MUN: dict[str, list[str]] = {
    "내경편": [
        "身形", "精", "氣", "神", "血", "夢", "聲音", "言語", "津液", "痰飮",
        "五臟六腑", "肝臟", "心臟", "脾臟", "肺臟", "腎臟",
        "膽腑", "胃腑", "小腸腑", "大腸腑", "膀胱腑", "三焦腑",
        "胞", "蟲", "小便", "大便",
    ],
    "외형편": [
        "頭", "面", "眼", "耳", "鼻", "口舌", "牙齒", "咽喉", "頸項", "背",
        "胸", "乳", "腹", "臍", "腰", "脇", "皮", "肉", "脈", "脉", "筋", "骨",
        "手", "足", "毛髮", "前陰", "後陰",
    ],
    "잡병편": [
        "天地運氣", "審病", "辨證", "診脈", "用藥", "吐", "汗", "下",
        "風", "寒", "寒上", "寒下", "暑", "濕", "燥", "火",
        "內傷", "虛勞", "霍亂", "嘔吐", "咳嗽", "積聚", "浮腫", "脹滿",
        "消渴", "黃疸", "黄疸", "痎瘧", "瘟疫", "邪祟",
        "癰疽", "癰疽上", "癰疽下", "諸瘡", "諸傷", "解毒", "救急",
        "怪疾", "雜方", "婦人", "小兒",
    ],
    "탕액편": [
        "湯液序例", "水部", "土部", "穀部", "人部", "禽部", "獸部", "魚部",
        "蟲部", "果部", "菜部", "草部", "木部", "玉部", "石部", "金部",
    ],
    "침구편": ["鍼灸"],
}

MUN_PYEON: dict[str, str] = {}
MUN_INDEX: dict[str, int] = {}
_gi = 0
for _py in PYEON_ORDER:
    for _m in _PYEON_MUN.get(_py, []):
        MUN_PYEON[_m] = _py
        MUN_INDEX[_m] = _gi
        _gi += 1

PYEON_INDEX = {p: i for i, p in enumerate(PYEON_ORDER)}


def pyeon_of(mun: str, fallback_location: str = "") -> str:
    if mun in MUN_PYEON:
        return MUN_PYEON[mun]
    if fallback_location:
        head = fallback_location.split(" > ")[0].strip()
        if head in PYEON_INDEX:
            return head
    return "기타"


def pyeon_sort_key(name: str) -> int:
    return PYEON_INDEX.get(name, len(PYEON_ORDER))


def mun_sort_key(name: str) -> tuple[int, str]:
    return (MUN_INDEX.get(name, 9999), name)
