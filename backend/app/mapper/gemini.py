from google import genai
from google.genai import types

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.mapper.schema import MapperOutput


class MapperError(Exception):
    def __init__(self, message: str, code: str = "mapper_error"):
        super().__init__(message)
        self.code = code  # mapper_error | mapper_rate_limited


class GeminiMapper:
    def __init__(self, system_prompt: str, model: str = GEMINI_MODEL, api_key: str = GEMINI_API_KEY):
        if not api_key or not model:
            raise MapperError("GEMINI_API_KEY and GEMINI_MODEL must be set.")
        self._client = genai.Client(api_key=api_key)
        self._model = model
        self._config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=MapperOutput,
            temperature=0,
        )

    def map(self, question: str) -> MapperOutput:
        last: Exception | None = None
        for _ in range(2):  # one retry for transient failures
            try:
                r = self._client.models.generate_content(model=self._model, contents=question, config=self._config)
                return MapperOutput.model_validate_json(r.text or "")
            except Exception as e:  # network, quota, invalid JSON, schema mismatch
                if getattr(e, "code", None) == 429:  # quota: retrying only burns more of it
                    raise MapperError("The language model quota is exhausted.", code="mapper_rate_limited") from e
                last = e
        raise MapperError(f"Mapper failed: {type(last).__name__}") from last
