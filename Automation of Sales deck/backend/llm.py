"""
llm.py
------
One small provider-agnostic LLM client for the chatbot (NL→SQL) and the ETL
monitor agent. Pick the backend with the LLM_PROVIDER env var:

    anthropic  — Claude (paid)            ANTHROPIC_API_KEY
    groq       — Groq (free tier)         GROQ_API_KEY
    gemini     — Google Gemini (free)     GEMINI_API_KEY
    openai     — OpenAI                    OPENAI_API_KEY
    openrouter — OpenRouter (free models)  OPENROUTER_API_KEY
    ollama     — local, free, private      (no key)

All non-Anthropic providers are OpenAI-compatible, so they share one code path.
`generate_json()` returns a parsed dict that conforms to the requested schema.
"""

from __future__ import annotations

import json
import logging
import os

logger = logging.getLogger(__name__)

# provider -> (base_url, api_key_env, default_model)
_OPENAI_COMPAT = {
    "groq":       ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "llama-3.3-70b-versatile"),
    "openai":     (None, "OPENAI_API_KEY", "gpt-4o-mini"),
    "gemini":     ("https://generativelanguage.googleapis.com/v1beta/openai/",
                   "GEMINI_API_KEY", "gemini-2.0-flash"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
                   "meta-llama/llama-3.3-70b-instruct:free"),
    "ollama":     ("http://localhost:11434/v1", "OLLAMA_API_KEY", "llama3.1"),
}


def _is_placeholder(key: str) -> bool:
    return (not key) or "REPLACE" in key or "dummy" in key.lower()


class LLM:
    def __init__(self, model: str | None = None):
        self.provider = os.environ.get("LLM_PROVIDER", "anthropic").strip().lower()
        self.model = model or os.environ.get("LLM_MODEL") or self._default_model()
        self.client = None
        self.kind = None
        self._init_client()

    # ------------------------------------------------------------------

    def _default_model(self) -> str:
        if self.provider == "anthropic":
            return os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")
        if self.provider in _OPENAI_COMPAT:
            return _OPENAI_COMPAT[self.provider][2]
        return "llama-3.3-70b-versatile"

    def _init_client(self) -> None:
        try:
            if self.provider == "anthropic":
                key = os.environ.get("ANTHROPIC_API_KEY", "")
                if _is_placeholder(key):
                    return
                import anthropic
                self.client = anthropic.Anthropic()
                self.kind = "anthropic"
            elif self.provider in _OPENAI_COMPAT:
                base, keyvar, _ = _OPENAI_COMPAT[self.provider]
                key = os.environ.get(keyvar) or ("ollama" if self.provider == "ollama" else "")
                if _is_placeholder(key):
                    return
                from openai import OpenAI
                self.client = OpenAI(base_url=base, api_key=key)
                self.kind = "openai"
            else:
                logger.warning("Unknown LLM_PROVIDER %r — chatbot/agent disabled", self.provider)
        except Exception as e:
            logger.warning("LLM init failed (provider=%s): %s", self.provider, e)

    def available(self) -> bool:
        return self.client is not None

    def describe(self) -> str:
        return f"{self.provider}:{self.model}" if self.client else f"{self.provider}(unconfigured)"

    # ------------------------------------------------------------------

    def generate_json(self, system: str, messages: list[dict], schema: dict,
                      max_tokens: int = 2000) -> dict:
        """Run a JSON-constrained completion and return the parsed object."""
        if not self.client:
            raise RuntimeError(f"LLM provider '{self.provider}' is not configured")

        if self.kind == "anthropic":
            resp = self.client.messages.create(
                model=self.model,
                max_tokens=max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                thinking={"type": "adaptive"},
                output_config={"effort": "medium",
                               "format": {"type": "json_schema", "schema": schema}},
            )
            text = next((b.text for b in resp.content if b.type == "text"), "{}")
            return json.loads(text)

        # OpenAI-compatible (Groq / Gemini / OpenAI / OpenRouter / Ollama)
        sys_msg = (system +
                   "\n\nReturn ONLY a single JSON object that matches this JSON schema "
                   "(no prose, no markdown fences):\n" + json.dumps(schema))
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": sys_msg}] + messages,
            response_format={"type": "json_object"},
            temperature=0,
            max_tokens=max_tokens,
        )
        text = (resp.choices[0].message.content or "{}").strip()
        # tolerate a stray code fence if the model adds one
        if text.startswith("```"):
            text = text.strip("`")
            text = text[text.find("{"):text.rfind("}") + 1]
        return json.loads(text)
