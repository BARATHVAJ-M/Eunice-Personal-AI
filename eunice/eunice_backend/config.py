import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "eunice.db"

# Ensure data directory exists
os.makedirs(DATA_DIR, exist_ok=True)

# LLM Configuration
OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5:1.5b"

# Memory / Context Configuration
MAX_HISTORY_MESSAGES = 10
