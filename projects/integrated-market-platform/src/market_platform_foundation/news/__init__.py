"""Canonical deterministic news/event ingestion, filtering, and replay.

Exports are resolved lazily. Importing any ``news`` submodule (the collector status
reader, a supervisor process, a test helper) used to execute the aggregator, provider,
pipeline and service modules as a side effect, even when the caller needed only one
stdlib-level piece. The public names and ``__all__`` are unchanged; each name imports
its owning module on first access and is cached afterwards.
"""

from __future__ import annotations

from importlib import import_module
from typing import Any

_EXPORTS = {
    "NewsAggregator": ".aggregator",
    "aggregate_news_items": ".aggregator",
    "default_pipeline_config": ".config",
    "verify_news_config": ".config",
    "FilterDecision": ".contracts",
    "FilterStage": ".contracts",
    "NewsArticleEvent": ".contracts",
    "PipelineConfig": ".contracts",
    "PipelineEventResult": ".contracts",
    "PublicationTimeQuality": ".contracts",
    "FixtureNewsProvider": ".fixture_provider",
    "NewsPipeline": ".pipeline",
    "order_accepted_events": ".pipeline",
    "FinnhubNewsClient": ".providers",
    "NewsApiClient": ".providers",
    "NewsReplayHarness": ".replay",
    "ReplayResult": ".replay",
    "NewsIntelligenceService": ".service",
}


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted({*globals(), *_EXPORTS})

__all__ = [
    "FilterDecision",
    "FilterStage",
    "FinnhubNewsClient",
    "FixtureNewsProvider",
    "NewsAggregator",
    "NewsApiClient",
    "NewsArticleEvent",
    "NewsIntelligenceService",
    "NewsPipeline",
    "NewsReplayHarness",
    "PipelineConfig",
    "PipelineEventResult",
    "PublicationTimeQuality",
    "ReplayResult",
    "aggregate_news_items",
    "default_pipeline_config",
    "order_accepted_events",
    "verify_news_config",
]
