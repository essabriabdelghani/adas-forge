"""Client LLM unique pour tous les agents. LiteLLM = 100+ fournisseurs (Gemini, Groq, OpenRouter, Ollama, Azure…)."""
from __future__ import annotations

import json
import re

from app.config import Settings


class LLMError(RuntimeError):
    pass


def extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise LLMError("No JSON object in model output")
    return json.loads(text[start:end + 1])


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
        if self.provider == "mock":
            from app.llm.mock import mock_response

            result = mock_response(task, context or {})
            if context is not None:
                context["generation"] = {"provider": "mock", "model": "mock", "task": task}
            return result
        import litellm

        litellm.drop_params = True
        last: Exception | None = None
        for model in [self.s.llm_model, self.s.llm_fallback_model]:
            for _ in range(2):  # 1 retry par modèle
                try:
                    resp = litellm.completion(
                        model=model, temperature=self.s.llm_temperature, timeout=self.s.llm_timeout_s,
                        response_format={"type": "json_object"},
                        messages=[{"role": "system", "content": system + "\nReply with a single JSON object only."},
                                  {"role": "user", "content": prompt}])
                    result = extract_json(resp.choices[0].message.content)
                    if context is not None:
                        context["generation"] = {"provider": "litellm", "model": model, "task": task,
                                                 "response_model": getattr(resp, "model", None),
                                                 "temperature": self.s.llm_temperature}
                    return result
                except Exception as exc:  # quota, JSON invalide, réseau… → retry puis modèle de secours
                    last = exc
        raise LLMError(f"All models failed: {last}")
