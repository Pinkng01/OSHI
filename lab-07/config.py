"""Local configuration; paths are independent of current working directory."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / 'data'
RAW_DIR = DATA_DIR / 'raw'
DOCS_DIR = DATA_DIR / 'docs'
OUTPUT = BASE_DIR / 'output'
CHUNKS_PATH = DATA_DIR / 'chunks.jsonl'
CHROMA_DIR = DATA_DIR / 'chroma'
CALIBRATION = OUTPUT / 'calibration.json'
OLLAMA_HOST = 'http://127.0.0.1:11434'
LLM_MODEL = os.getenv('LLM_MODEL', 'gemma3:4b')
EMBED_MODEL = os.getenv('EMBED_MODEL', 'bge-m3')
COLLECTION = 'owasp_cheatsheets'
CHUNK_SIZE = 1500
CHUNK_OVERLAP = 200
TOP_K = 6
MIN_SIMILARITY = 0.35
NUM_CTX = 8192
for folder in (RAW_DIR, DOCS_DIR, OUTPUT):
    folder.mkdir(parents=True, exist_ok=True)


def ollama_client():
    import ollama
    return ollama.Client(host=OLLAMA_HOST, timeout=300, trust_env=False)
