"""Deterministic backstop for "show both definitions".

A bare "sales" (or "return rate", "active distributors") with no qualifier must show both owners' definitions
whatever the language model's `bare_concept` flag says. The check reads the question text, so it only sees
English wording; for other languages it returns None and the mapper's flag decides.
"""
import re

from app.semantic.catalog import Catalog, Metric


def _has(text: str, words: list[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", text) for w in words)


def bare_status(question: str, metric: Metric, catalog: Catalog) -> bool | None:
    """True: a bare term, show both. False: a qualifier picks one definition. None: cannot tell from the text."""
    if not metric.pair_with:
        return None
    partner = catalog.metrics[metric.pair_with]
    text = question.lower()
    if _has(text, [*metric.qualifiers, *partner.qualifiers]):
        return False
    if _has(text, [*metric.bare_terms, *partner.bare_terms]):
        return True
    return None
