"""Runtime configuration (environment-driven, stdlib only)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    app_name: str = "CyberSentinel AI"
    version: str = "0.1.0"
    repo_root: Path = REPO_ROOT
    data_dir: Path = field(default_factory=lambda: Path(_env("CS_DATA_DIR", str(REPO_ROOT / "data"))))
    rules_file: Path = field(default_factory=lambda: Path(_env("CS_RULES_FILE", str(REPO_ROOT / "data" / "rules" / "risk_rules.v1.yaml"))))
    synthetic_csv: Path = field(default_factory=lambda: Path(_env("CS_SYNTHETIC_CSV", str(REPO_ROOT / "data" / "synthetic" / "complaints.csv"))))
    fixtures_dir: Path = field(
        default_factory=lambda: Path(_env("CS_FIXTURES_DIR", str(REPO_ROOT / "data" / "fixtures" / "sites")))
    )
    # Local model services (unused by the deterministic core)
    ollama_url: str = field(default_factory=lambda: _env("OLLAMA_URL", "http://localhost:11434"))
    llm_model: str = field(default_factory=lambda: _env("CS_LLM_MODEL", "qwen3:4b-instruct"))
    embedding_model: str = field(default_factory=lambda: _env("CS_EMBED_MODEL", "intfloat/multilingual-e5-small"))
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "postgresql://cybersentinel:cybersentinel@localhost:5432/cybersentinel"))
    # Safety: only these hosts may be inspected without analyst approval; local demo fixtures
    inspector_allowlist: tuple[str, ...] = field(
        default_factory=lambda: tuple(filter(None, _env("CS_INSPECTOR_ALLOWLIST", "").split(",")))
    )
