"""On-disk cache of raw Gemini responses so a run repeats offline. One JSON file per system; resumable after a 429."""
import hashlib
import json
import os
from pathlib import Path

CACHE_DIR = Path(__file__).parent / "cache"


class NotCached(Exception):
    pass


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Cache:
    def __init__(self, name: str):
        self.path = CACHE_DIR / f"{name}.json"
        self.data: dict = json.loads(self.path.read_text()) if self.path.exists() else {}

    @staticmethod
    def key(model: str, prompt: str, contents: str, sample: int) -> str:
        return digest(f"{model}\n{digest(prompt)}\n{sample}\n{contents}")

    def get(self, key: str):
        return self.data.get(key)

    def put(self, key: str, value: dict) -> None:
        self.data[key] = value
        CACHE_DIR.mkdir(exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False))
        os.replace(tmp, self.path)


def usage_of(response) -> dict:
    u = getattr(response, "usage_metadata", None)
    return {"prompt": getattr(u, "prompt_token_count", None), "output": getattr(u, "candidates_token_count", None),
            "total": getattr(u, "total_token_count", None)}
