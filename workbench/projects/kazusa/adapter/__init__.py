"""OpenAI-compatible provider adapter for Kazusa.

``llm.py`` is the local-first client with an owned-cloud fallback;
``server.py`` is the HTTP endpoint Kazusa points a custom provider's address
at. ``router.py`` is the multi-provider router with character-fit model
selection: a pool of free, refillable endpoints, per-provider models, a
failover chain on 429/503/unavailable, and a "plus workflow" that picks the
model that fits a character's thinking tier.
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
from .router import (
    CharacterSpec,
    ModelSpec,
    ProviderSpec,
    RateLimited,
    Router,
    RouterConfig,
    default_pool,
    derive_thinking,
    pick_model,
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
    "Router",
    "RouterConfig",
    "ProviderSpec",
    "ModelSpec",
    "CharacterSpec",
    "RateLimited",
    "default_pool",
    "derive_thinking",
    "pick_model",
]
