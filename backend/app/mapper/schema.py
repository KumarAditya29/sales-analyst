from typing import Literal

from pydantic import BaseModel

from app.semantic.periods import PeriodSpec


class Filter(BaseModel):
    dim: str
    values: list[str]


class MapperOutput(BaseModel):
    """What the LLM may return. It names a metric, a period and dimensions. It never writes SQL or numbers."""

    kind: Literal["metric", "clarify", "unsupported"]
    metric_ids: list[str] = []
    period: PeriodSpec | None = None
    bare_concept: bool = False  # true only for a generic term ("sales", "return rate") with no gross/net/Finance/Sales Ops qualifier
    group_by: list[str] = []
    filters: list[Filter] = []
    clarify_question: str | None = None
    clarify_options: list[str] = []  # 2 to 5 short answers the user can click; the system re-asks through the full pipeline
    requested_concept: str | None = None
    unsupported_reason: str | None = None
