"""약재 메타데이터: 코퍼스 전용(합성) 약재의 표준 한자/한글/학명/분류.

온톨로지 본초 노드는 aliases 에서 대표 한자를 뽑아 자동 구성하고,
온톨로지에 없는 합성 term 은 아래 표로 보완한다.
"""
from __future__ import annotations

import re

from .normalize import fold, hanja_only
from .ontology import Ontology

_PAREN_HANJA = re.compile(r"[가-힣]+\(([㐀-䶿一-鿿]{2,8})\)")
# 간체자 지표 — 이게 없는 alias(정자체)를 대표 한자로 선호
_SIMPLIFIED = set("当帰归参药术兰双叶产气应会写单丰问闻医风龙贝见")


def _canonical_hanja(aliases) -> str:
    cands = [fold(a) for a in aliases if hanja_only(fold(a)) and 2 <= len(fold(a)) <= 8]
    # 1) 한글(漢字) 형태의 괄호 안 한자 (큐레이터가 지정한 대표형)
    for a in aliases:
        m = _PAREN_HANJA.search(a)
        if m:
            return fold(m.group(1))
    if not cands:
        return ""
    # 2) 간체자 없는 것 우선, 그 다음 짧은 것
    cands.sort(key=lambda s: (sum(c in _SIMPLIFIED for c in s), len(s)))
    return cands[0]

# 합성 약재 표준화 표: id -> (대표한자, 이명한자, 학명/기원, 분류)
SYNTHETIC_HERB_META: dict[str, tuple[str, str, str, str]] = {
    "봉출": ("蓬朮", "莪朮·蓬莪朮", "Curcuma zedoaria 뿌리줄기", "행기파혈약"),
    "두충": ("杜仲", "杜冲", "Eucommia ulmoides 줄기껍질", "보양약"),
    "나복자": ("蘿葍子", "萊菔子", "Raphanus sativus 씨", "소식약"),
    "진교": ("秦艽", "秦芁", "Gentiana macrophylla 뿌리", "거풍습약"),
    "용뇌": ("龍腦", "片腦·氷片", "Dryobalanops aromatica 수지 결정(보르네올)", "개규약"),
    "붕사": ("硼砂", "䃃砂·鵬砂", "천연 붕산나트륨(Borax)", "외용·화담약"),
    "백렴": ("白蘞", "白斂", "Ampelopsis japonica 덩이뿌리", "청열해독약"),
    "나미": ("糯米", "찹쌀", "Oryza sativa var. glutinosa", "보기·부형약"),
    "청상자": ("靑葙子", "靑箱子", "Celosia argentea 씨", "청간명목약"),
    "황랍": ("黃蠟", "蜂蠟", "꿀벌집에서 얻은 밀랍(Cera flava)", "부형·수렴약"),
    "천련자": ("川楝子", "川練肉·金鈴子", "Melia toosendan 열매", "행기약"),
    "고련근피": ("苦楝根皮", "苦練根", "Melia azedarach 뿌리껍질", "구충약"),
    "비상": ("砒霜", "砒礵·信石", "천연 삼산화비소(As2O3)·독약", "외용·부식약"),
    "전갈": ("全蝎", "蝎梢·全蠍", "Buthus martensii 전체", "식풍지경약"),
    "합분": ("蛤粉", "海蛤粉", "대합류 껍질 가루", "청폐화담약"),
    "향유": ("香油", "麻油·脂麻油", "참깨 기름(Sesamum indicum)", "부형·윤조약"),
    "녹두": ("菉豆", "綠豆", "Vigna radiata 씨", "청열해독약"),
    "혈여탄": ("血餘炭", "亂髮灰·髮灰", "사람 머리카락을 태운 것", "지혈약"),
    "견우자": ("牽牛子", "白丑·黑丑·黑牽牛", "Ipomoea nil 씨", "사하축수약"),
    "백교향": ("白膠香", "楓香脂", "Liquidambar formosana 수지", "활혈·생기약"),
    "맹충": ("虻蟲", "虻虫", "Tabanus 암컷 전체(등에)", "파혈약"),
    "하마": ("蟾蜍", "蝦蟆", "Bufo 두꺼비 전체", "해독·소종약"),
    "천웅": ("天雄", "", "Aconitum carmichaeli 세장형 덩이뿌리(부자류)", "온리약·독약"),
    "염초": ("焰硝", "芒硝·朴硝", "천연 질산칼륨/황산나트륨류", "사하·연견약"),
    "앵속각": ("罌粟殼", "鸎粟殼·御米殼", "Papaver somniferum 열매껍질", "수렴·지해약"),
    "진창미": ("陳倉米", "倉米·陳廩米", "오래 묵은 쌀", "화중·지사약"),
    "연지": ("胭脂", "臙脂", "잇꽃·연지벌레 유래 붉은 안료", "외용·활혈약"),
    "연예": ("蓮鬚", "蓮花蘂·蓮蘂", "Nelumbo nucifera 수술", "고삽약"),
    "용치": ("龍齒", "", "큰 포유동물 이빨 화석", "진심안신약"),
    "인유": ("人乳", "人乳汁", "사람 젖", "보음·윤조약"),
    "생지황": ("生地黃", "生乾地黃·鮮地黃", "Rehmannia glutinosa 신선한/말린 뿌리(비증제)", "청열양혈약"),
}


def build_herb_meta(onto: Ontology | None = None) -> dict[str, dict]:
    """herb_id -> {hanja, name_ko, aka, origin, category, source}."""
    onto = onto or Ontology.load()
    out: dict[str, dict] = {}

    for n in onto.group("본초"):
        hanja = _canonical_hanja(n.aliases)
        aka = " · ".join(dict.fromkeys(
            fold(a) for a in n.aliases
            if hanja_only(fold(a)) and fold(a) != hanja and len(fold(a)) <= 6
        ))[:60]
        out[n.id] = {
            "hanja": hanja, "name_ko": n.id, "aka": aka,
            "origin": "", "category": "", "source": "ontology",
        }

    for hid, (hanja, aka, origin, cat) in SYNTHETIC_HERB_META.items():
        out[hid] = {
            "hanja": hanja, "name_ko": hid, "aka": aka,
            "origin": origin, "category": cat, "source": "synthetic",
        }
    return out
