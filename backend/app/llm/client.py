"""Client LLM unique pour tous les agents. LiteLLM = 100+ fournisseurs (Gemini, Groq, OpenRouter, Ollama, Azure…)."""
from __future__ import annotations

import json
import re

from app.config import Settings
from app.reliability import ATTEMPT, MODEL_CALL, Failure, guard


class LLMError(RuntimeError):
    pass


def extract_json(text: str) -> dict:
    text = re.sub(r"(?:^```(?:json)?)|(?:```$)", "", text.strip(), flags=re.M).strip()
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise LLMError("Duplicate field")
        return obj

    value = json.loads(text, object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise LLMError("Expected one JSON object")
    return value


class LLMClient:
    def __init__(self, settings: Settings):
        self.s = settings

    @property
    def provider(self) -> str:
        return self.s.resolved_llm_provider

    @property
    def label(self) -> str:
        return "mock (offline)" if self.provider == "mock" else self.s.llm_model

    def complete_json(self, task: str, system: str, prompt: str, context: dict | None = None) -> dict:
        """Return JSON and, when a context is supplied, record the provider that answered."""
        provider = self.provider
        fallback = self.s.llm_fallback_model
        model = fallback if ATTEMPT.get() > 1 and fallback else self.s.llm_model
        if provider == "mock":
            model = "mock"
        guard([model, system, prompt])
        call = MODEL_CALL.get()
        if call is not None:
            call.update(task=task, provider=provider, model=model)
        if provider == "mock":
            from app.llm.mock import mock_response

            result = mock_response(task, context or {})
            if context is not None:
                context["generation"] = {"provider": "mock", "model": "mock", "task": task}
            return result
        import litellm

        # The node runner owns the retry budget and records every attempt.
        resp = litellm.completion(
            model=model, temperature=self.s.llm_temperature, timeout=self.s.llm_timeout_s,
            num_retries=0, drop_params=True, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system + "\nReply with a single JSON object only."},
                      {"role": "user", "content": prompt}])
        try:
            result = extract_json(resp.choices[0].message.content)
        except (IndexError, AttributeError, TypeError, ValueError, LLMError):
            raise Failure("llm_output") from None
        if context is not None:
            context["generation"] = {"provider": "litellm", "model": model, "task": task,
                                     "response_model": getattr(resp, "model", None),
                                     "temperature": self.s.llm_temperature}
        return result
