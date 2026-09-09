"""경로·상수 정의."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / "source"
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"

# 원천 데이터
XML_PATH = SOURCE_DIR / "동의보감_처방집_소팅.xml"
ONTOLOGY_PATH = SOURCE_DIR / "full_ontology_evidence.json"
WONMUN_MD_PATH = SOURCE_DIR / "[동의보감]_허준_1613년.md"

# 산출물
SQLITE_PATH = DATA_DIR / "prescriptions.sqlite"
VOCAB_HERBS_PATH = DATA_DIR / "vocab_herbs.json"
VOCAB_SYMPTOMS_PATH = DATA_DIR / "vocab_symptoms.json"
HERB_MATRIX_PATH = DATA_DIR / "herbs_matrix.npz"
SYMPTOM_MATRIX_PATH = DATA_DIR / "symptoms_matrix.npz"
HERB_FAISS_PATH = DATA_DIR / "herbs.faiss"
SYMPTOM_FAISS_PATH = DATA_DIR / "symptoms.faiss"
UNMATCHED_MD_PATH = DATA_DIR / "unmatched_terms.md"
MUN_MAP_PATH = DATA_DIR / "mun_map.csv"
BUILD_LOG_PATH = LOG_DIR / "build_log.md"

ONTOLOGY_GROUPS = ("본초", "병증", "변증", "경혈")
HERB_GROUP = "본초"
SYMPTOM_GROUPS = ("병증", "변증")

for _d in (DATA_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)
