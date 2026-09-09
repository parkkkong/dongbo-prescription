"""온톨로지 사전: full_ontology_evidence.json → 그룹별 alias→node_id 최장일치 사전.

- 원문(XML)은 한자, 온톨로지 node id 는 한글이므로, 한자 이명이 유일한 다리다.
- 이명 충돌(같은 한자가 여러 node 를 가리킴)은 corpus count 가 큰 쪽을 채택하고 기록한다.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import cached_property

from .config import HERB_GROUP, ONTOLOGY_PATH, SYMPTOM_GROUPS
from .normalize import fold, hanja_only

# 이명 문자열에 섞여 있는 메타데이터 접두(약전 판본 등): "ChP 2025: 백출" → "백출"
_META_PREFIX_RE = re.compile(r"^\s*(?:ChP\s*\d{4}|부록|참고|이명|별명|출전|\d{4})\s*[:：]\s*")
# 로마자·가나 병기가 섞인 alias 는 한자/한글 어느 쪽으로도 안 쓴다
_HAS_LATIN_RE = re.compile(r"[A-Za-z]")
_HANGUL_ONLY_RE = re.compile(r"^[가-힣]+$")
# 이명으로 부적절한 한글 토큰
_HANGUL_STOP = {"부록", "참고", "이명", "별명", "출전", "동의어"}

# (a) 온톨로지에 있는 node 로의 이체자/오자 보정. 값 = 대표 표기(id 또는 한자 이명).
_MANUAL_HERB_ALIAS = {
    "白芷": "백지(白芝)",       # 사전에는 白芝 로만 존재
    "陳皮": "진피(陳皮)", "陣皮": "진피(陳皮)",   # 陳→陣 오자
    "黄栢": "황백", "黃栢": "황백", "栢子仁": "백자인", "側栢葉": "측백엽",
    "條芩": "황금", "片芩": "황금", "子芩": "황금",
    "南星": "천남성", "生南星": "천남성",
    "川椒": "산초", "蜀椒": "산초", "花椒": "산초",
    "官桂": "육계", "辣桂": "육계",
    "免絲子": "토사자", "兎絲子": "토사자", "菟絲子": "토사자",
    "蟬殼": "선퇴", "蟬蛻": "선퇴", "蟬退": "선퇴",
    "山査肉": "산사", "山楂肉": "산사", "山査": "산사", "山楂": "산사",
    "鼠粘子": "우방자", "牛蒡子": "우방자",
    "牧丹": "목단피", "牧丹皮": "목단피", "牡丹皮": "목단피",
    "朴硝": "망초(芒草)", "芒硝": "망초(芒草)", "馬牙硝": "망초(芒草)",
    "味子": "오미자", "北五味": "오미자", "遼五味": "오미자",
    "白茯苓": "복령", "赤茯苓": "복령", "赤伏苓": "복령", "白茯神": "복신",
    "菖蒲": "석창포",
    # 한계#4 보강 — 원문 빈출 미매칭 약재 (freq 4~10대)
    "山梔仁": "치자", "山梔子": "치자", "梔子仁": "치자",
    "黄蓮": "황련", "黃蓮": "황련",
    "神麯": "신국", "神麴": "신국", "夏麯": "신국", "夏麴": "신국",
    "白彊蠶": "백강잠", "白殭蠶": "백강잠", "殭蠶": "백강잠", "僵蠶": "백강잠",
    "葵子": "동규자", "冬葵子": "동규자",
    "脂麻": "흑지마", "黑脂麻": "흑지마", "胡麻": "흑지마",
    "薄桂": "육계", "桂心": "육계", "桂枝": "계지",
    "烏賊魚骨": "해표초", "海螵蛸": "해표초",
}

# (b) 온톨로지에 아예 없는 원문 빈출 약재 → 코퍼스 전용 합성 term id.
#     벡터 어휘는 (온톨로지 본초 ∪ 파싱된 herb_id) 이므로 그대로 1급 term 이 된다.
_CORPUS_ONLY_HERBS = {
    "蓬朮": "봉출", "蓬术": "봉출", "蓬莪朮": "봉출", "莪朮": "봉출",
    "杜冲": "두충", "杜沖": "두충", "杜仲": "두충",
    "蘿葍子": "나복자", "萊菔子": "나복자", "蘿蔔子": "나복자", "蘿葍": "나복자",
    "秦艽": "진교",
    "片腦": "용뇌", "龍腦": "용뇌",
    "䃃砂": "붕사", "鵬砂": "붕사", "硼砂": "붕사",
    "白斂": "백렴", "白蘞": "백렴",
    "糯米": "나미",
    "靑箱子": "청상자", "靑葙子": "청상자",
    "黄蠟": "황랍", "黃蠟": "황랍",
    "川練肉": "천련자", "川楝子": "천련자", "川練子": "천련자",
    "砒礵": "비상", "砒霜": "비상",
    "蝎梢": "전갈", "全蝎": "전갈", "全蠍": "전갈",
    "蛤粉": "합분", "香油": "향유",
    "菉豆": "녹두", "綠豆": "녹두", "菉豆粉": "녹두",
    # 한계#4 — 온톨로지 결손 빈출 약재
    "苦練根": "고련근피", "苦楝根": "고련근피", "川楝根": "고련근피",
    "亂髮": "혈여탄", "血餘": "혈여탄", "髮灰": "혈여탄", "亂髮灰": "혈여탄",
    "白丑": "견우자", "黑丑": "견우자", "黑牽牛": "견우자", "牽牛子": "견우자",
    "白膠香": "백교향",
    "虻虫": "맹충", "虻蟲": "맹충",
    "蝦蟆": "하마", "蟾蜍": "하마",
    "天雄": "천웅",
    "焰硝": "염초", "焰硝末": "염초",
    "鸎粟殼": "앵속각", "罌粟殼": "앵속각", "御米殼": "앵속각",
    "陳倉米": "진창미", "倉米": "진창미",
    "胭脂": "연지",
    "蓮花蘂": "연예", "蓮蘂": "연예", "蓮鬚": "연예",
    "龍齒": "용치", "人乳": "인유", "人乳汁": "인유",
}

# (c) 온톨로지 매핑을 의도적으로 덮어쓰는 강제 오버라이드 (마지막에 적용).
#     근거: 生地黃(청열양혈)과 熟地黃(보혈자음)은 방제학상 전혀 다른 약. 온톨로지는
#     生地黃을 '지황' 노드로 병합해 두어 임상 구분이 사라진다 → 生地黃을 분리한다.
_HERB_OVERRIDE = {
    "生地黄": "생지황", "生地黃": "생지황", "生乾地黄": "생지황", "鮮地黄": "생지황",
}


@dataclass
class Node:
    id: str
    group: str
    label: str
    count: int
    token_count: int
    aliases: tuple[str, ...]


@dataclass
class Lexicon:
    """한 그룹(본초/병증/변증...)의 한자 이명 → node_id 최장일치 사전."""

    group: str
    hanja: dict[str, str] = field(default_factory=dict)   # folded 한자 alias -> node_id
    hangul: dict[str, str] = field(default_factory=dict)   # folded 한글 alias -> node_id
    collisions: list[tuple[str, str, str]] = field(default_factory=list)  # (alias, kept, dropped)
    max_len: int = 1

    def match_at(self, text: str, i: int) -> tuple[str, int] | None:
        """text[i:] 앞부분에서 최장일치되는 (node_id, 길이) 반환."""
        upper = min(self.max_len, len(text) - i)
        for L in range(upper, 0, -1):
            nid = self.hanja.get(text[i : i + L])
            if nid is not None:
                return nid, L
        return None


class Ontology:
    def __init__(self, nodes: list[Node]):
        self.nodes: dict[str, Node] = {n.id: n for n in nodes}
        self._by_group: dict[str, list[Node]] = {}
        for n in nodes:
            self._by_group.setdefault(n.group, []).append(n)
        self.unresolved_manual: list[tuple[str, str]] = []
        self.corpus_only_ids: set[str] = set()

    # ---- 로딩 ----
    @classmethod
    def load(cls, path=ONTOLOGY_PATH) -> "Ontology":
        raw = json.loads(path.read_text(encoding="utf-8"))
        nodes = []
        for r in raw.get("nodes", []):
            nodes.append(
                Node(
                    id=r["id"],
                    group=r.get("group", ""),
                    label=r.get("label", r["id"]),
                    count=int(r.get("count", 0) or 0),
                    token_count=int(r.get("token_count", 0) or 0),
                    aliases=tuple(r.get("aliases") or ()),
                )
            )
        return cls(nodes)

    def group(self, name: str) -> list[Node]:
        return self._by_group.get(name, [])

    def _clean_aliases(self, node: "Node") -> tuple[list[str], list[str]]:
        """node 의 이명을 (한자 리스트, 한글 리스트) 로 정제."""
        hanja: list[str] = []
        hangul: list[str] = []
        seeds = list(node.aliases) + [node.id]
        m = re.match(r"^([가-힣]+)\(([㐀-䶿一-鿿]+)\)$", node.id)
        if m:
            seeds += [m.group(1), m.group(2)]
        for a in seeds:
            if not a:
                continue
            a = _META_PREFIX_RE.sub("", a)
            a = fold(a).strip()
            if not a or _HAS_LATIN_RE.search(a):
                continue
            if hanja_only(a):
                hanja.append(a)
            elif _HANGUL_ONLY_RE.match(a) and a not in _HANGUL_STOP:
                hangul.append(a)
        return hanja, hangul

    # ---- 사전 구축 ----
    def build_lexicon(self, group: str) -> Lexicon:
        lex = Lexicon(group=group)
        # count 오름차순으로 넣고 큰 count 가 덮어쓰도록 → 충돌 시 빈도 큰 node 채택
        nodes = sorted(self.group(group), key=lambda n: n.count)
        for n in nodes:
            h_list, k_list = self._clean_aliases(n)
            for a in h_list:
                if a in lex.hanja and lex.hanja[a] != n.id:
                    lex.collisions.append((a, n.id, lex.hanja[a]))
                lex.hanja[a] = n.id
            for a in k_list:
                lex.hangul.setdefault(a, n.id)
        # 수동 보정 (본초 전용)
        if group == HERB_GROUP:
            for hj, target in _MANUAL_HERB_ALIAS.items():
                hj = fold(hj)
                nid = self._resolve_target(target, lex)
                if nid:
                    lex.hanja.setdefault(hj, nid)
                else:
                    self.unresolved_manual.append((hj, target))
            for hj, synth in _CORPUS_ONLY_HERBS.items():
                lex.hanja.setdefault(fold(hj), synth)
                self.corpus_only_ids.add(synth)
            for hj, forced in _HERB_OVERRIDE.items():   # 강제 오버라이드 (덮어쓰기)
                lex.hanja[fold(hj)] = forced
                if forced not in self.nodes:
                    self.corpus_only_ids.add(forced)
        lex.max_len = max((len(k) for k in lex.hanja), default=1)
        return lex

    def _resolve_target(self, target: str, lex: "Lexicon") -> str | None:
        if target in self.nodes:
            return target
        if target in lex.hangul:
            return lex.hangul[target]
        for n in self.group(HERB_GROUP):
            if n.id == target or fold(n.id) == fold(target):
                return n.id
        return None

    @cached_property
    def herb_lex(self) -> Lexicon:
        return self.build_lexicon(HERB_GROUP)

    @cached_property
    def symptom_lex(self) -> Lexicon:
        """병증+변증 통합 사전 (검색 공간이 동일하므로 한 사전으로)."""
        merged = Lexicon(group="+".join(SYMPTOM_GROUPS))
        for g in SYMPTOM_GROUPS:
            sub = self.build_lexicon(g)
            for k, v in sub.hanja.items():
                if k in merged.hanja and merged.hanja[k] != v:
                    merged.collisions.append((k, v, merged.hanja[k]))
                else:
                    merged.hanja[k] = v
            for k, v in sub.hangul.items():
                merged.hangul.setdefault(k, v)
        merged.max_len = max((len(k) for k in merged.hanja), default=1)
        return merged

    # ---- 미매칭 후보 추천 ----
    def suggest(self, token: str, group: str, limit: int = 3) -> list[tuple[str, float]]:
        """미매칭 한자 토큰에 대해 이명 부분일치로 후보 node_id 추천."""
        token = fold(token)
        cands: list[tuple[str, float]] = []
        pool = self.group(group) if group in self._by_group else [
            n for g in (group.split("+")) for n in self.group(g)
        ]
        for n in pool:
            best = 0.0
            for a in n.aliases:
                a = fold(a)
                if not a:
                    continue
                if token == a:
                    best = 1.0
                elif token in a or a in token:
                    best = max(best, min(len(token), len(a)) / max(len(token), len(a)))
            if best:
                cands.append((n.id, round(best, 2)))
        cands.sort(key=lambda x: x[1], reverse=True)
        return cands[:limit]
