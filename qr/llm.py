"""Thin OpenAI-compatible chat client. Any server speaking /v1/chat/completions works (Ollama, vLLM,
llama.cpp server, ...). Every call is logged to the trace with prompt, raw output, latency and tokens."""
from __future__ import annotations

import json
import time

from openai import OpenAI

from .config import EmbedConfig, LLMConfig


class LLM:
    def __init__(self, cfg: LLMConfig | None = None):
        self.cfg = cfg or LLMConfig()
        self.client = OpenAI(base_url=self.cfg.base_url, api_key=self.cfg.api_key, timeout=self.cfg.timeout_s)

    def chat(self, messages: list[dict], tools: list[dict] | None = None, tracer=None, parent_step=None,
             label: str = "model_call", json_mode: bool = False) -> dict:
        kw = dict(model=self.cfg.model, messages=messages, temperature=self.cfg.temperature,
                  max_tokens=self.cfg.max_tokens)
        if tools:
            kw["tools"] = tools
        if json_mode:
            kw["response_format"] = {"type": "json_object"}
        if self.cfg.extra_body:
            kw["extra_body"] = self.cfg.extra_body
        t0 = time.time()
        err, resp = None, None
        try:
            resp = self.client.chat.completions.create(**kw)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"
        ms = (time.time() - t0) * 1000
        out = {"content": None, "tool_calls": [], "finish_reason": None, "error": err}
        tin = tout = None
        if resp is not None:
            m = resp.choices[0].message
            out["content"] = m.content
            out["finish_reason"] = resp.choices[0].finish_reason
            for tc in m.tool_calls or []:
                out["tool_calls"].append({"id": tc.id, "name": tc.function.name, "arguments": tc.function.arguments})
            if resp.usage:
                tin, tout = resp.usage.prompt_tokens, resp.usage.completion_tokens
        if tracer:
            out["step"] = tracer.log("model_call", tool=None, parent_step=parent_step,
                                     input={"label": label, "messages": messages,
                                            "tools": [t["function"]["name"] for t in tools or []]},
                                     output={k: v for k, v in out.items() if k != "error"},
                                     latency_ms=ms, tokens_in=tin, tokens_out=tout, model=self.cfg.model,
                                     error=err, extra={"server": self.cfg.base_url, "label": label})
        out.update(tokens_in=tin, tokens_out=tout, latency_ms=ms)
        return out


def parse_args(raw) -> tuple[dict, str | None]:
    """Tool-call arguments from small models are sometimes malformed JSON; repair what is safe to repair."""
    if isinstance(raw, dict):
        return raw, None
    try:
        v = json.loads(raw or "{}")
        return (v if isinstance(v, dict) else {}), None
    except json.JSONDecodeError as e:
        s = (raw or "").strip()
        if s.startswith("{") and not s.endswith("}"):
            try:
                return json.loads(s + "}"), None
            except json.JSONDecodeError:
                pass
        return {}, f"invalid JSON arguments: {e}"


class Embedder:
    def __init__(self, cfg: EmbedConfig | None = None):
        self.cfg = cfg or EmbedConfig()
        self.client = OpenAI(base_url=self.cfg.base_url, api_key=self.cfg.api_key, timeout=300)

    def embed(self, texts: list[str], is_query: bool = False, batch: int = 32) -> list[list[float]]:
        prefix = self.cfg.query_prefix if is_query else self.cfg.doc_prefix
        out = []
        for i in range(0, len(texts), batch):
            part = [prefix + t[:2000] for t in texts[i:i + batch]]   # stay inside the embedder's context
            r = self.client.embeddings.create(model=self.cfg.model, input=part)
            out += [d.embedding for d in r.data]
        return out
