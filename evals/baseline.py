"""The naive text-to-SQL baseline Kumar approved: the same Gemini model, the raw table schemas and the data dictionary,
no cleaning rules, no metric layer, no access control in code. Who is asking is told to the model in plain text, as a naive bot would."""
import sys
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app import db  # noqa: E402
from app.config import EXTRACT_DATE, GEMINI_API_KEY, GEMINI_MODEL  # noqa: E402
from llm_cache import Cache, NotCached, usage_of  # noqa: E402

DICTIONARY = ROOT / "pack" / "context" / "documents" / "08-data-dictionary.md"


class BaselineOut(BaseModel):
    sql: str | None
    explanation: str


class RateLimited(Exception):
    pass


def build_prompt() -> str:
    con = db.connect()
    parts = []
    for (t,) in con.execute("select table_name from information_schema.tables where table_schema = 'main' order by 1").fetchall():
        cols = ", ".join(f"{c[0]} {c[1]}" for c in con.execute(f"describe {t}").fetchall())
        parts.append(f"{t}({cols})")
    schema = "\n".join(parts)
    return (
        "You are a sales data analyst for an agri-inputs company. Answer the user's question by writing ONE DuckDB SQL SELECT query "
        f"against the warehouse tables below. The data was extracted on {EXTRACT_DATE}. The fiscal year runs October to September.\n"
        'Reply as JSON {"sql": <the query, or null if the question cannot be answered from this data>, "explanation": <one sentence on what the query computes, '
        "or why you cannot answer>}.\n\n"
        f"TABLES\n{schema}\n\nDATA DICTIONARY\n{DICTIONARY.read_text()}"
    )


def contents_for(user: dict, question: str) -> str:
    where = ", ".join(f"{k} {v}" for k, v in [("region", user.get("region")), ("sub-region", user.get("sub_region")),
                                              ("territory", user.get("territory_code"))] if v)
    who = f"The person asking is user {user['user_id']}, a {user['role']}" + (f" ({where})" if where else " (global)") + "."
    return f"{who}\nQuestion: {question}"


class Baseline:
    def __init__(self, cache: Cache | None = None, live: bool = False):
        self.cache, self.live = cache or Cache("baseline"), live
        self.model = GEMINI_MODEL
        self.prompt = build_prompt()
        self._client = None

    def generate(self, user: dict, question: str, sample: int) -> dict:
        contents = contents_for(user, question)
        key = self.cache.key(self.model, self.prompt, contents, sample)
        hit = self.cache.get(key)
        if hit is not None:
            return hit
        if not self.live:
            raise NotCached(f"baseline sample {sample} not cached")
        if self._client is None:
            self._client = genai.Client(api_key=GEMINI_API_KEY)
        cfg = types.GenerateContentConfig(system_instruction=self.prompt, response_mime_type="application/json",
                                          response_schema=BaselineOut, temperature=0)
        try:
            r = self._client.models.generate_content(model=self.model, contents=contents, config=cfg)
        except Exception as e:
            if getattr(e, "code", None) == 429:
                raise RateLimited("Gemini quota exhausted") from e
            raise
        out = BaselineOut.model_validate_json(r.text or "").model_dump()
        out["usage"] = usage_of(r)
        self.cache.put(key, out)
        return out


def execute(sql: str | None) -> dict:
    """Run the baseline's SQL the way a naive bot would, on the read-only connection (row limit and timeout from app.db)."""
    if not sql:
        return {"ran": False, "cols": [], "rows": [], "error": None}
    try:
        cols, rows = db.run(db.connect(), sql)
        return {"ran": True, "cols": cols, "rows": [list(r) for r in rows], "error": None}
    except Exception as e:  # a naive bot's SQL can simply be wrong
        return {"ran": True, "cols": [], "rows": [], "error": f"{type(e).__name__}: {str(e)[:200]}"}
