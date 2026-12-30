"""Thin OpenAI-compatible provider adapter for Kazusa.

See ``llm.py`` for the client and ``server.py`` for the HTTP endpoint Kazusa
points a custom provider's address at.
"""

from .config import AdapterConfig, Provider
from .llm import (
    AdapterError,
    BudgetExceeded,
    NoProviderAvailable,
    ProviderAdapter,
    default_transport,
    estimate_tokens,
)

__all__ = [
    "AdapterConfig",
    "Provider",
    "ProviderAdapter",
    "AdapterError",
    "BudgetExceeded",
    "NoProviderAvailable",
    "default_transport",
    "estimate_tokens",
]
