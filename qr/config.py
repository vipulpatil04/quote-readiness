"""All model/server settings come from environment (.env). Swapping the LLM = editing config, never code."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.getenv("QR_DATA_DIR", ROOT / "data"))
PARSED_DIR = Path(os.getenv("QR_PARSED_DIR", ROOT / "parsed"))
RUNS_DIR = Path(os.getenv("QR_RUNS_DIR", ROOT / "runs"))


@dataclass
class LLMConfig:
    base_url: str = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
    api_key: str = os.getenv("LLM_API_KEY", "none")
    model: str = os.getenv("LLM_MODEL", "qwen3-4b-instruct-16k")
    temperature: float = float(os.getenv("LLM_TEMPERATURE", "0.2"))
    max_tokens: int = int(os.getenv("LLM_MAX_TOKENS", "1200"))
    timeout_s: float = float(os.getenv("LLM_TIMEOUT_S", "300"))
    # optional server-specific request fields, e.g. '{"chat_template_kwargs": {"enable_thinking": false}}' for vLLM
    extra_body: dict = field(default_factory=lambda: json.loads(os.getenv("LLM_EXTRA_BODY", "{}") or "{}"))

    def public(self) -> dict:
        """Safe to put in traces/UI (no key)."""
        return {"base_url": self.base_url, "model": self.model, "temperature": self.temperature,
                "max_tokens": self.max_tokens}


@dataclass
class EmbedConfig:
    base_url: str = os.getenv("EMBED_BASE_URL", "http://localhost:11434/v1")
    api_key: str = os.getenv("EMBED_API_KEY", "none")
    model: str = os.getenv("EMBED_MODEL", "nomic-embed-text")
    # nomic-embed-text expects task prefixes; set both to "" for models that don't
    doc_prefix: str = os.getenv("EMBED_DOC_PREFIX", "search_document: ")
    query_prefix: str = os.getenv("EMBED_QUERY_PREFIX", "search_query: ")
