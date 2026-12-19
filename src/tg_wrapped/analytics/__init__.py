"""Analytics subpackage for text NLP, persona, and Year Wrapped metrics."""

from tg_wrapped.analytics.engine import MultiYearAnalyzer, YearAggregator, analyze_stream
from tg_wrapped.analytics.persona import (
    book_comparison,
    compute_badges,
    determine_archetype,
    determine_chronotype,
)

__all__ = [
    "MultiYearAnalyzer",
    "YearAggregator",
    "analyze_stream",
    "book_comparison",
    "compute_badges",
    "determine_archetype",
    "determine_chronotype",
]
