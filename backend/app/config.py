import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

WAREHOUSE_PATH = ROOT / os.getenv("WAREHOUSE_PATH", "pack/data/warehouse.duckdb")
PERMISSION_MATRIX_PATH = ROOT / "pack" / "data" / "permission_matrix.csv"
ROW_LIMIT = int(os.getenv("ROW_LIMIT", "1000"))
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "")
EXTRACT_DATE = "2026-09-30"
