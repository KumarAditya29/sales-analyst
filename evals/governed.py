"""The real GeminiMapper with its raw responses cached, so the real AnalystService (validate, authorize, compile, guard, run,
freshness) can be replayed offline. `sample` is set by the runner before each ask."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import GEMINI_API_KEY, GEMINI_MODEL  # noqa: E402
from app.mapper.gemini import GeminiMapper, MapperError  # noqa: E402
from app.mapper.known_values import load_known_values  # noqa: E402
from app.mapper.prompt import build_system_prompt  # noqa: E402
from app.mapper.schema import MapperOutput  # noqa: E402
from app.semantic.catalog import load_catalog  # noqa: E402
from llm_cache import Cache, NotCached, usage_of  # noqa: E402


class CachedMapper:
    def __init__(self, cache: Cache | None = None, live: bool = False):
        self.cache, self.live, self.sample = cache or Cache("governed"), live, 0
        self.model = GEMINI_MODEL
        self.prompt = build_system_prompt(load_catalog(), load_known_values())
        self._real = GeminiMapper(self.prompt) if live else None

    def map(self, question: str) -> MapperOutput:
        key = self.cache.key(self.model, self.prompt, question, self.sample)
        hit = self.cache.get(key)
        if hit is None:
            if not self.live:
                raise NotCached(f"mapper sample {self.sample} not cached")
            r = self._real._client.models.generate_content(model=self._real._model, contents=question, config=self._real._config)
            hit = {"text": r.text or "", "usage": usage_of(r)}
            try:
                MapperOutput.model_validate_json(hit["text"])
            except Exception as e:
                raise MapperError(f"Mapper failed: {type(e).__name__}") from e
            self.cache.put(key, hit)
        return MapperOutput.model_validate_json(hit["text"])
