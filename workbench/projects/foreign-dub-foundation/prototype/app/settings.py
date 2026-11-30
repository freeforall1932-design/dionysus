"""Local settings (API key etc.). Never commit the settings file."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def settings_path() -> Path:
    return Path.home() / ".foreign-dub-foundation" / "settings.json"


@dataclass
class AppSettings:
    provider: str = "mock"
    quality: str = "medium"
    target_language: str = "en"
    gemini_api_key: str = field(default="", repr=False)
    export_mode: str = "target_only"  # target_only | bilingual | source_only
    # B6: name/term consistency — {"Hero": "Aria"} applied by providers that support it
    glossary: dict[str, str] = field(default_factory=dict)

    def save(self) -> Path:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        # avoid printing key in logs accidentally
        p.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            p.chmod(0o600)
        except OSError:
            pass
        return p

    @classmethod
    def load(cls) -> "AppSettings":
        p = settings_path()
        if not p.is_file():
            return cls()
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})
