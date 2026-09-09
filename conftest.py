"""루트 conftest — 저장소 루트를 import 경로에 추가.

`pip install -e .` 없이도 `pytest` 로 `dongbo` 패키지를 import 할 수 있게 한다.
실제 테스트는 반드시 프로젝트 venv 에서 실행: `.venv/bin/python -m pytest`
(numpy/faiss 등 의존성 필요).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

collect_ignore_glob: list[str] = []
try:  # 의존성 없는 환경(시스템 python 등)에서는 테스트 수집 자체를 건너뛴다
    import numpy  # noqa: F401
except ModuleNotFoundError:
    collect_ignore_glob = ["tests/*"]
