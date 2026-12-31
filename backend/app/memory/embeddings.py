"""Embeddings pour la mémoire long terme. `hash` = 100 % offline ; `litellm` = n'importe quel fournisseur."""
from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedder:
    """Feature hashing (mots + bigrammes) : sans modèle ni clé API. Qualité modeste mais déterministe."""

    def __init__(self, dim: int = 384):
        self.dim, self.name = dim, f"hash-{dim}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dim
            toks = re.findall(r"\w+", text.lower())
            feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:])]
            for f in feats:
                h = int(hashlib.md5(f.encode(), usedforsecurity=False).hexdigest(), 16)
                vec[h % self.dim] += 1.0 if (h >> 64) & 1 else -1.0
            norm = math.sqrt(sum(x * x for x in vec)) or 1.0
            out.append([x / norm for x in vec])
        return out


class LiteLLMEmbedder:
    def __init__(self, model: str):
        self.model, self.name = model, f"litellm:{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        import litellm

        resp = litellm.embedding(model=self.model, input=texts, timeout=30, num_retries=0)
        return [d["embedding"] for d in resp.data]


def make_embedder(provider: str, model: str) -> Embedder:
    return LiteLLMEmbedder(model) if provider == "litellm" else HashEmbedder()