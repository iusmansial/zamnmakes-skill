"""Paths and reproducible clip keys. No environment-specific asset paths."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[2]
ASSETS=ROOT/'assets'
FPS=30
RATE=48000
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]
def checksum(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8'))
STYLE=load(ROOT/'references/style.json')
