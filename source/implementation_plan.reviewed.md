# 동의보감 처방 벡터 DB 구축 계획 (개정본)

> 원본: `implementation_plan.md` — 이 파일은 실제 데이터(XML·온톨로지 JSON·원문 MD) 대조 검증 후
> 보충한 개정본이다. 원본은 그대로 두고 별도 파일로 관리한다.
> 검증일 기준 확인 사항과 사용자 결정(§7)을 반영했다.

---

## 1. 목표

동의보감 처방을 **병증 피처**와 **약재 피처(용량 포함)**로 구조화하고, 모델 없이(model-free)
멀티핫 + IDF 가중 희소벡터로 표현해 FAISS 로컬 인덱스에 저장한다.

지원 질의:

- **처방 조회**: 처방 ID → 구성요소(병증·약재·용량·조제법·출전) 반환
- **병증 → 처방**: 병증 ID 리스트 → 코사인 유사도 상위 처방
- **약재 → 처방**: 약재(+용량) → 코사인 유사도 상위 처방
- **역방향 참고**: 처방 결과에 연결된 병증/변증·원문 위치·별칭 처방을 링크로 노출

핵심 인식: **작업량의 대부분은 한문 처방문 파싱**이다. 임베딩·인덱싱은 4천 건 규모에서 자명한 단계다.

---

## 2. 데이터 자산 (실측)

| 파일 | 크기 | 실측 내용 | 용도 |
|---|---|---|---|
| `동의보감_처방집_소팅.xml` | 1.3 MB | HWPML 내보내기. `<CHAR>` 블록 4,018개. `《門ː證》` 헤더 4,014개(고유 737). 처방 인스턴스 약 3,300~4,000건(파서 확정 후 확정), 고유 한글명 약 2,854, 동명이방 약 469 | 처방 원천 |
| `full_ontology_evidence.json` | 37 MB | nodes 2,939개 **전부 `aliases` 보유**(한자·간체·한글·이명·로마자). 그룹: 병증 1,597 / 경혈 420 / 본초 615 / 변증 307. 한자 포함 이명 4,896개. edges 95,426(`sent_pids`·`sec_pids`). passages 2,694 | **표준 용어·이명 사전(정본)** |
| `full_ontology.json` | 6.6 MB | nodes 979 / edges 77,943. **`aliases` 필드 없음** | 사용 안 함(원본 계획의 지정 오류) |
| `[동의보감]_허준_1613년.md` | 4.3 MB | 프런트매터는 문서 1개(편별·조문별 yaml 없음). 헤딩 2,872개(`##` 116=門급, `###` 2,750=조문). 블록 앵커 없음 | 원문 근거 텍스트·위치 참조 |
| `동의보감_지식그래프.html` | 38 MB | 시각화 산출물 | 사용 안 함 |

주의:
- 원본 계획이 지정한 `full_ontology.json`에는 이명이 없다. **사전 정본은 `full_ontology_evidence.json`**.
- 원본 계획 §"원본 위치 컬럼(동의보감.md의 yaml 참조)" 전제는 성립하지 않는다. MD에는 조문별 yaml이 없고
  3단계 헤딩(`편 → 門 → 조문`)만 있다. 위치 참조는 **헤딩 경로 + 라인 번호**로 한다(§4).

---

## 3. 파싱이 어려운 이유 (원본 계획 미반영 항목)

1. **약재가 구분자 없이 붙은 한자열**: `熟地黃生地黃天門冬黃芩…` → 약재 사전 최장일치 분해 필요.
   - 실현성 확인: 본초 순수 한자 이명 1,060개 사전으로 샘플 6개 처방 분해 시 첫 시도 적중률 90%+.
2. **수치(修治) 글자**: `炮·灸·炒·煨·製·酒洗·生·熟` 등이 약재명 앞뒤에 붙음. 전처리로 분리하거나 속성으로 보관.
   - 예: `生地黃`이 `生` 미소비로 `지황`에 오분해됨 → 수치 접두/접미 사전 필요.
3. **고전 도량형**: `各一兩·三錢·七分·十粒·百丸·三片`(兩·錢·分·푼·리·粒·箇·片·匙…, `各`=각각). 단위 문법 파서 필요.
4. **동명이방**: 같은 이름·다른 병문 처방 469건 → 처방 ID를 이름만으로 쓸 수 없음(§4).
5. **참조/별칭 전용 처방**: `一名○○湯`, `卽…門…也`, `與…同` 형태. 약재 리스트 없음 → 벡터화 제외, 링크로 저장(§4, §7-5).
6. **병증 신호가 헤더만으로 부족**: `《門ː證》`의 證 728종 중 온톨로지 정확 일치 224종(31%). 나머지는
   `肺虛藥·傷寒咽痛·痰飮治法` 같은 소제목 문구. 진짜 병증은 `◆治…` 적응증 문장에서 최장일치로 추출.
7. **문단 훼손**: `PAGENUM`·`PAGEHIDING`이 `<CHAR>`를 이름 중간에서 분할 → 재조립 선행.
8. **한자 이체자**: `黃/黄`, `眞/真`, `並/并` → NFKC + 이체자 폴딩.
9. **데이터 품질 리스크**: `白芷`(백지)가 온톨로지에 `白芝`로 보이는 흔적 등 → 매핑 검토 대상.

---

## 4. 처방 데이터 모델

### 처방 ID (결정 §7-4)

```
prescription_id = <slug(한글명)> "__" <門> "_" <證slug>
```

- 동명이방을 복합키로 분리. 충돌 시 뒤에 `_2`, `_3` 부여.
- `source_location` 컬럼(문자열): `편 > 門 > 조문제목` 헤딩 경로.
- `source_md_line` 컬럼(정수): `[동의보감]_허준_1613년.md`의 해당 조문 헤딩 라인 번호.
- `source_xml_index` 컬럼(정수): XML 내 처방 순번(재조립 후).
- XML의 축약 門(`神`, `頭`, `口舌`)과 MD의 전체 門(`身形` 등) 대응표를 별도 관리(수작업 검수 82개).

### 테이블 (SQLite)

| 테이블 | 주요 컬럼 |
|---|---|
| `prescriptions` | `id`, `name_ko`, `name_hanja`, `mun`, `jeung`, `indication_text`, `prep_method`, `source_ref`(출전), `source_location`, `source_md_line`, `source_xml_index`, `is_reference`(참조 전용 여부) |
| `prescription_herbs` | `presc_id`, `herb_id`, `susi`(수치 방법), `dose_text`(원문 그대로), `dose_value`(수치화), `dose_unit`, `dose_ratio`(처방 내 상대 비율) |
| `prescription_symptoms` | `presc_id`, `term_id`, `group`(병증/변증), `source`(header/indication), `confidence` |
| `links` | `from_id`, `to_ref`(대상 처방 id 또는 원문 문자열), `relation`(`一名`/`卽`/`與_同`), `resolved`(대상 id 확정 여부) |
| `unmatched` | `token`, `group_guess`, `freq`, `candidate_ids`, `example_presc`, `checked` |

용량(결정 §7-2): **상대 비율(`dose_ratio`)과 원문 절대 용량(`dose_text`/`dose_value`/`dose_unit`)을 함께 보관**한다.
벡터에는 `dose_ratio`를 쓰고, 절대 용량은 조회·표시·재현용 메타데이터로 유지한다.

---

## 5. 파이프라인

### A. 전처리
1. BOM 제거, HWPML 엔티티 정리, `<CHAR>` 문단 재조립(`PAGENUM`/`PAGEHIDING` 병합).
2. NFKC + 한자 이체자 폴딩.
3. 처방 경계 분리 → `{name_ko, name_hanja, mun, jeung, indication_text, herb_body, prep_method, source_ref}`.
4. 참조/별칭 전용 처방 판별(약재 본문 없음 + `一名`/`卽…也`/`與…同` 패턴) → `is_reference=1`, `links` 적재.

### B. 사전 구축 (`full_ontology_evidence.json`)
5. 그룹별 `한자·한글 이명 → node_id` 최장일치 사전(본초/병증/변증). 이체자 폴딩 반영.
6. 수치 글자 사전, 도량형 단위 문법 정의.
7. IDF 계산용 문서 빈도(각 term_id가 등장한 처방 수) 집계.

### C. 파싱
8. `herb_body` → 수치 분리 → 최장일치 토크나이즈 → `[(herb_id, susi, dose_text)]`.
9. 도량형 파서로 `dose_text` → `(dose_value, dose_unit)`; 처방 합계 대비 `dose_ratio` 산출(`各`=동일 분배).
10. `indication_text` + `jeung` → 최장일치 → 병증/변증 `term_id` 리스트(+ `source`, `confidence`).
11. 미매칭 토큰 → `unmatched` 적재 → **`unmatched_terms.md` 체크박스 파일 생성**(결정 §7-3):
    ```
    - [ ] `熟地黃` | 본초 | 추정: 숙지황(0.82) | 예: 가감감로음__口舌_口臭
    ```
    사람이 체크·보정 → 재적용 스크립트 → 재파싱.

### D. 벡터화 & 인덱스 (결정 §7-1: model-free)
12. **약재 벡터**: 차원 = 본초 term 수. 값 = `dose_ratio` × `IDF(herb)`.
13. **병증 벡터**: 차원 = 병증+변증 term 수. 값 = 멀티핫 × `IDF(term)`(헤더 유래는 가중치 축소 옵션).
14. 두 벡터 각각 L2 정규화 → **FAISS 인덱스 2개**: `herbs.index`, `symptoms.index`, 둘 다 `IndexFlatIP`(내적 = 코사인).
15. `id ↔ row` 매핑과 메타데이터는 SQLite(§4).

### E. 검색 API
- `GET /prescription/{id}` → 구성요소 + `links`(별칭·참조 처방) + `source_location`.
- `POST /search/by_symptoms` → 병증 term_id 리스트 → 쿼리 벡터(멀티핫×IDF) → `symptoms.index` Top-K.
- `POST /search/by_herbs` → 약재(+용량) → 쿼리 벡터(ratio×IDF) → `herbs.index` Top-K.
- `GET /unmatched` → `unmatched_terms.md` 다운로드.
- 참조 전용 처방은 검색 결과에서 제외하되, 결과의 `links`로 도달 가능(결정 §7-5).

### F. 검증
- **단위**: 문단 재조립, NFKC/이체자 폴딩, 최장일치, 도량형 파서, 벡터 차원 일치.
- **회귀(자동 정답셋)**: 각 처방을 자기 `jeung`으로 병증 검색 → self-rank가 상위 X% 이내.
- **커버리지 리포트**: 약재 매칭률 / 병증 매칭률 / 참조 처방 비율 / `unmatched` 건수 추이.
- **수동**: 대표 처방 조회 정확성, 대표 병증 Top-5 타당성 육안 검토, `unmatched_terms.md` 보정 왕복.

---

## 6. 산출물

```
data/
  prescriptions.sqlite       # 메타데이터 전체
  herbs.index                # FAISS (약재 공간)
  symptoms.index             # FAISS (병증 공간)
  vocab_herbs.json           # term_id ↔ 차원 인덱스
  vocab_symptoms.json
  mun_map.csv                # XML 축약 門 ↔ MD 전체 門 (수작업 검수)
  unmatched_terms.md         # 체크박스 보정 파일
```

---

## 7. 사용자 결정 반영

| # | 결정 | 반영 위치 |
|---|---|---|
| 1 | 임베딩: **model-free 멀티핫 + IDF** | §5-D 12~14. 한국어 LM·GPU 미사용 |
| 2 | 약재 벡터 값: **처방 내 상대 용량 비율 + 원처방 절대 용량 병행 보관** | §4 `prescription_herbs`, §5-C 9, §5-D 12 |
| 3 | 미매핑 출력: **`.md` 체크박스** | §5-C 11 `unmatched_terms.md` |
| 4 | 처방 ID: **이름 + 門ː證 복합키 + 원본 위치 컬럼** (MD는 yaml 없음 → 헤딩 경로+라인으로 대체) | §4 |
| 5 | 참조/별칭 처방: **링크로 연결, 필요 시 이동** | §4 `links`, §5-A 4, §5-E |

---

## 8. 남은 리스크 / 확인 필요

- XML 축약 門 82개 ↔ MD 전체 門 대응표는 **수작업 검수** 필요(자동 매칭 후 확인).
- `full_ontology_evidence.json`의 온톨로지 오탈자(예: `白芷`/`白芝`) → 사전 구축 시 1차 스크리닝.
- 처방 인스턴스 정확한 건수는 파서 확정 후 고정(현재 3,300~4,000 추정).
- `passages`(2,694) 연결은 term–passage edge(`sent_pids`)로 가능하나 초기 범위에서 제외 가능(옵션).
- 대용량 원본 데이터(`*.json` 37MB, `*.html` 38MB)는 Git 추적 부적합 → `.gitignore` 등록 권장(별건).

---

**다음 단계**: 이 개정본 승인 시 §5-A(전처리)부터 착수. 승인 전까지 코드 미작성.

---

## 9. 구현 노트 (착수 후 반영된 사항)

- **환경**: 시스템 python(3.14)에 pip 부재 → `uv` 설치 후 `uv venv --python 3.12`,
  `numpy`/`faiss-cpu`/`fastapi`/`uvicorn`/`pytest` 설치. FAISS 도 실제 사용(선택적 저장),
  기본 검색 경로는 numpy 행렬(4천 건 규모, faiss 미설치 환경 호환).
- **모듈 구성**: `dongbo/{normalize,ontology,hwpml,units,herbs,symptoms,pipeline,vector,search,evaluate,cli,api}.py`
- **커버리지(빌드 실측)**: 처방 4,013 / 약재 보유 90.6% / 병증 추출 86.2% / MD 위치 매칭 80.2%
- **회귀평가**: symptom self-rank recall@10 = 1.00 (median rank 1), herb self-rank recall@1 = 0.93
- 상세는 `logs/build_log.md`.
