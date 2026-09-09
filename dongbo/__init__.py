"""동의보감 처방 벡터 DB (순수 표준 라이브러리 구현).

파이프라인: HWPML 파싱 → 용어 매핑 → 희소벡터화 → 코사인 검색.
개정 계획: source/implementation_plan.reviewed.md
"""

__version__ = "0.1.0"
