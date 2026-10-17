from app.mapper.schema import Filter, MapperOutput
from app.mapper.gemini import MapperError
from app.semantic.periods import PeriodSpec


class FakeMapper:
    """Deterministic stand-in for tests and for running without a key. `canned` maps an exact question to an
    output (or an exception to raise); anything else gets a tiny keyword rule."""

    def __init__(self, canned: dict[str, MapperOutput | Exception] | None = None):
        self.canned = canned or {}
        self.calls: list[str] = []

    def map(self, question: str) -> MapperOutput:
        self.calls.append(question)
        if question in self.canned:
            hit = self.canned[question]
            if isinstance(hit, Exception):
                raise hit
            return hit
        q = question.lower()
        if "margin" in q or "forecast" in q:
            return MapperOutput(kind="unsupported", requested_concept="gross margin" if "margin" in q else "forecast",
                                unsupported_reason="Not a governed metric.")
        if "target" in q:
            mid = "target_achievement"
        elif "net sales" in q:
            mid = "net_sales"
        elif "sales" in q:
            mid = "sales_gross"
        else:
            raise MapperError("fake mapper has no rule for this question")
        filters = [Filter(dim="sub_region", values=["BR-South"])] if "brazil south" in q else []
        bare = mid == "sales_gross" and "gross" not in q
        return MapperOutput(kind="metric", metric_ids=[mid], filters=filters, bare_concept=bare,
                            period=PeriodSpec(type="fiscal_quarter", fiscal_year=2025, quarter=4))
