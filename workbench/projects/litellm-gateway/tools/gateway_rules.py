"""Constants and helpers shared by the gateway linter and the rotation builder.

Both tools must agree on what "the shared Gemini tier", "a retired model" and "a
key reference" mean. Keeping them here is the only way that agreement is real:
the linter applies the rules, the builder refuses to write a plan that would
break them, and neither re-implements the other's copy.

Stdlib only, no network, no I/O beyond what the callers pass in.
"""

from __future__ import annotations

import re

# The shared Gemini tier the two virtual keys are capped against (owner's source
# document, §6). It bounds consumer demand, not the number of keys a plan may use.
SHARED_GEMINI_RPM = 60

# Model slugs the owner ruled out: gemini-2.5-flash is deprecated (1 Dec 2026).
RETIRED_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-1.5-flash")

# The oldest LiteLLM release the gateway's image pin may use. GHSA-237m-2qxv-ww7c
# (a semantic-cache cross-tenant response leak) is patched in 1.101.0, so any
# pin below this floor is a known-vulnerable pin. The linter enforces this as a
# hard error on the litellm image tag; the decision on top of it (bump to the
# version this repo actually tests) stays with the owner.
MIN_SAFE_LITELLM_VERSION = "1.101.0"

# The owner's rule: fall back to a different provider, never to a duplicate
# account and never to a Google-hosted OpenRouter mirror.
GEMINI_HOSTED_MIRRORS = ("openrouter/google", "openrouter/gemini")

# A credential reference is an environment-variable NAME. Anything that looks
# like key material (a prefix, a long base64-ish blob) is rejected, so a plan can
# never smuggle a secret into a committed file.
KEY_ENV_RE = re.compile(r"[A-Z][A-Z0-9_]{2,63}")

# LiteLLM reads ``os.environ/<NAME>``; the builder emits exactly that form.
ENV_PREFIX = "os.environ/"


def model_provider(model: str) -> str:
    """The provider prefix of a LiteLLM model string (``gemini/x`` -> ``gemini``)."""
    return str(model or "").split("/", 1)[0]


def is_env_reference(value: str) -> bool:
    """True when *value* is ``os.environ/NAME`` and nothing else."""
    text = str(value or "")
    if not text.startswith(ENV_PREFIX):
        return False
    return bool(KEY_ENV_RE.fullmatch(text[len(ENV_PREFIX):]))


def looks_like_key_material(value: str) -> bool:
    """Heuristic for pasted secrets, used to give a better refusal message."""
    text = str(value or "")
    if len(text) < 20:
        return False
    if text.startswith(("sk-", "sk_", "AIza", "gsk_", "xai-", "ghp_", "Bearer ")):
        return True
    return bool(re.fullmatch(r"[A-Za-z0-9_\-\.]{32,}", text))
