# 빌드 로그 — 2026-09-09 14:10

- 빌드 소요: **11.3s**
- 산출물: `prescriptions.sqlite`, `herbs_matrix.npz`, `symptoms_matrix.npz`, `vocab_*.json`, `herbs.faiss`/`symptoms.faiss`, `unmatched_terms.md`, `mun_map.csv`

## 파이프라인 통계

| 지표 | 값 |
|---|---|
| 처방 수 | 4013 |
| 약재 보유 처방 | 3634 (90.6%) |
| 병증 추출 처방 비율 | 86.2% |
| 참조 전용 처방 | 202 |
| 동명이방 (이름 중복) | 436 |
| 약재 행(prescription_herbs) | 26232 |
| 병증 행(prescription_symptoms) | 11709 |
| 링크 행 | 400 |
| 약재 어휘 크기 | 474 |
| 병증 어휘 크기 | 1199 |
| 코퍼스 전용 약재 term | 17 (나미, 나복자, 녹두, 두충, 백렴, 봉출, 붕사, 비상, 생지황, 용뇌, 전갈, 진교, 천련자, 청상자, 합분, 향유, 황랍) |
| 원문 위치(MD 라인) 매칭 | 3219 |
| 약재 미매칭 조각 (총/고유) | 5395 / 2193 |

## 회귀 평가 (self-rank)

```json
{
  "symptom_self_rank": {
    "n": 3811,
    "recall@1": 0.9441,
    "recall@5": 0.9774,
    "recall@10": 0.9929,
    "mrr": 0.959,
    "median_rank": 1,
    "mean_rank": 1.3
  },
  "herb_self_rank_sanity": {
    "n": 3566,
    "recall@1": 0.9333,
    "recall@5": 0.9938,
    "recall@10": 0.9978,
    "mrr": 0.9607,
    "median_rank": 1,
    "mean_rank": 1.2
  }
}
```

- `symptom_self_rank`: 처방의 병증 term 으로 재검색 시 자기 순위. recall@10 이 신호 지표.
- `herb_self_rank_sanity`: 약재 term 재검색 시 자기 1위 여부(인덱스 정상 동작 확인).

## 자율 진행 중 내린 판단 (로그)

1. **FAISS → 순수 numpy 코사인 + FAISS 선택적 저장**
   시스템 python 에 pip 부재 → uv 로 3.12 venv 구성 후 numpy/faiss-cpu 설치.
   4천 건 규모라 numpy 정면 계산(≈1ms)으로 충분. FAISS 인덱스도 함께 저장하되
   검색 경로는 numpy 행렬을 기본으로 사용(faiss 미설치 환경 호환).
2. **온톨로지 정본 = full_ontology_evidence.json** (계획서 지정 full_ontology.json 은 aliases 없음).
3. **약재 어휘 = 온톨로지 본초 ∪ 코퍼스 발견 약재**.
   온톨로지에 없는 빈출 약재(봉출·두충·나복자·진교 등)는 `_CORPUS_ONLY_HERBS` 로 합성 term 부여.
4. **이체자 폴딩**: 黃→黄, 爲→为 등 최소 집합. 원문·이명 양쪽에 동일 적용.
5. **처방 ID = slug(한글명)__門_證slug (+ 충돌 시 #n)**. 동명이방 분리.
6. **원문 위치**: 동의보감 MD 에 조문별 yaml 이 없어 3단계 헤딩(편>門>조문) 경로 + 라인번호로 대체.
7. **병증 소스 가중**: indication=1.0 / jeung=0.7 / mun=0.5 (max 취합).
8. **等分/少許**: 용량 텍스트가 아닌 '균등배분' 플래그로 처리 → 해당 처방 약재 ratio = 1/n.

## 알려진 한계 / 후속 과제

- 약재 파싱 미매칭 조각 대부분은 1글자 노이즈(色·尾·梢·仁 등 약재명 파편, 접속/조제 잔재).
  `data/unmatched_terms.md` 체크박스로 보정 루프 가능.
- 온톨로지 결손 약재: 봉출·두충·나복자·진교 등은 합성 term 이라 이명/표준화 정보가 없음.
- XML 축약 門(神·頭 등) ↔ MD 전체 門(身形 등) 매칭은 근사. `data/mun_map.csv` 수작업 검수 필요.
- 적응증(治…)에서 병증 추출은 최장일치 기반이라 문맥 음성/부정 표현("不惡寒") 미반영.
- 참조 전용 처방(202건)은 벡터 대상에서 제외, links 테이블로만 연결.
- 병증 검색어가 門급 상위어(`咳嗽`·`積聚` 등)면 하위 vocab term 으로 확장(`喘`→담천·효천…).
  단 데이터에 하위 term 이 없는 순수 門명(`咳嗽` 자체)은 해석 실패 → 구체적 證으로 질의 필요.

