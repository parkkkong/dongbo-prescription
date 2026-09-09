# dongbo-prescription — 동의보감 처방 벡터 DB

동의보감(東醫寶鑑)의 모든 처방을 **병증 피처**와 **약재 피처(용량 포함)**로 구조화하고,
모델 없이(멀티핫 + IDF) 희소벡터로 표현해 코사인 유사도 검색을 제공한다.

- 처방명 → 구성요소(병증·약재·용량·조제법·출전·원문 위치)
- 병증 리스트 → 유사 처방 순위
- 약재(+용량) → 유사 처방 순위
- 참조/별칭 처방은 `links` 로 연결

계획서: [`source/implementation_plan.reviewed.md`](source/implementation_plan.reviewed.md)
빌드 로그: [`logs/build_log.md`](logs/build_log.md)

## 설치

```bash
uv venv --python 3.12 .venv
uv pip install numpy faiss-cpu fastapi uvicorn pytest
```

원천 데이터(git 미포함, `source/` 에 위치):
`동의보감_처방집_소팅.xml`, `full_ontology_evidence.json`, `[동의보감]_허준_1613년.md`

## 빌드

```bash
.venv/bin/python -m dongbo.cli build
```

→ `data/prescriptions.sqlite`, `data/herbs_matrix.npz`, `data/symptoms_matrix.npz`,
`data/vocab_*.json`, `data/herbs.faiss`·`data/symptoms.faiss`,
`data/unmatched_terms.md`(보정용), `data/mun_map.csv`, `logs/build_log.md`

## 사용

```bash
# 처방 상세
.venv/bin/python -m dongbo.cli show 자음강화탕

# 병증 → 처방
.venv/bin/python -m dongbo.cli symptoms 頭痛 眩暈 -k 10

# 약재 → 처방 (四物湯 구성)
.venv/bin/python -m dongbo.cli herbs 當歸 川芎 白芍藥 熟地黃

# 유사 처방
.venv/bin/python -m dongbo.cli similar 사물탕 --space herbs

# 통계 / 회귀평가
.venv/bin/python -m dongbo.cli stats
.venv/bin/python -m dongbo.cli eval
```

### REST API

```bash
.venv/bin/uvicorn dongbo.api:app
```

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET  | `/prescription/{id_or_name}` | 처방 상세 + links |
| POST | `/search/by_symptoms` | `{"symptoms": ["頭痛","眩暈"], "k": 10}` |
| POST | `/search/by_herbs` | `{"herbs": ["當歸","川芎"], "weights": {...}, "k": 10}` |
| GET  | `/similar/{id_or_name}?space=herbs` | 유사 처방 |
| GET  | `/unmatched` | 미매칭 약재 토큰(마크다운) |

## 구조

| 모듈 | 역할 |
|---|---|
| `dongbo/normalize.py` | BOM/태그 제거, NFKC, 한자 이체자 폴딩 |
| `dongbo/ontology.py` | `full_ontology_evidence.json` → 그룹별 alias→id 최장일치 사전 |
| `dongbo/hwpml.py` | HWPML XML → 처방 레코드(《門ː證》◆ 기준 분리) |
| `dongbo/units.py` | 고전 도량형(兩·錢·分·粒…) → 分 환산 |
| `dongbo/herbs.py` | 약재열 최장일치 토크나이즈 + 수치(修治) + 용량 |
| `dongbo/symptoms.py` | 적응증·證 → 병증/변증 term |
| `dongbo/pipeline.py` | 전체 빌드 → SQLite + 산출물 |
| `dongbo/vector.py` | 멀티핫+IDF 희소벡터 · 행렬/FAISS |
| `dongbo/search.py` | 검색 코어 |
| `dongbo/evaluate.py` | self-rank 회귀 평가 |
| `dongbo/cli.py` · `dongbo/api.py` | CLI · REST |

## 테스트

**반드시 venv 에서 실행** (numpy·faiss 필요):

```bash
.venv/bin/python -m pytest -q
```

`moai gate` (git pre-commit) 는 시스템 pytest 를 쓰므로 `.moai/config/sections/gate.yaml`
에서 `pytest` 스텝을 껐다. 커밋 전 테스트는 위 명령으로 직접 확인한다.

## CLI 요약

| 명령 | 설명 |
|---|---|
| `dongbo build` | XML→DB→벡터 전체 빌드 + self-rank 평가 + `logs/build_log.md` |
| `dongbo show <id\|이름>` | 처방 상세 (약재·용량·병증·원문위치·링크) |
| `dongbo herbs <한자…>` | 약재 → 처방 검색 |
| `dongbo symptoms <한자…>` | 병증 → 처방 검색 (門급 상위어도 지원) |
| `dongbo herb <약재>` | 약재 메타데이터 (한자·이명·기원·분류) |
| `dongbo similar <id\|이름>` | 유사 처방 |
| `dongbo stats` / `dongbo eval` | DB 통계 / 회귀 평가 |
