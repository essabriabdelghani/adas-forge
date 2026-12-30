"""Configuration centralisée (variables d'environnement / fichier .env)."""
import os
from typing import Literal

from pydantic import Field, SecretStr
from functools import lru_cache

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()  # exporte aussi les clés API vers os.environ pour LiteLLM

_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "AZURE_API_KEY")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM (via LiteLLM : changer de fournisseur = changer une variable) ---
    llm_provider: Literal["auto", "litellm", "mock"] = "auto"  # auto | litellm | mock
    llm_model: str = "gemini/gemini-2.0-flash"
    llm_fallback_model: str = "groq/llama-3.3-70b-versatile"
    llm_temperature: float = 0.2
    llm_timeout_s: float = Field(60, gt=0, le=300)
    llm_max_attempts: int = Field(3, ge=1, le=5)
    retry_backoff_s: float = Field(0.5, ge=0, le=5)
    tool_timeout_s: float = Field(60, gt=0, le=300)
    max_graph_steps: int = Field(100, ge=1, le=500)
    max_recoveries: int = Field(3, ge=1, le=10)
    dataset_dir: str | None = None  # read-only data root, defaults to data_dir
    nexar_mode: Literal["auto", "required", "off"] = "auto"

    # --- Embeddings pour la mémoire long terme ---
    embedding_provider: str = "hash"  # hash (offline, 0 dépendance) | litellm
    embedding_model: str = "gemini/text-embedding-004"

    # --- Stockage ---
    shutdown_grace_s: float = Field(30, ge=0, le=600)
    data_dir: str = "data"
    checkpoint_backend: Literal["sqlite", "memory"] = "sqlite"  # sqlite | memory  (mémoire court terme)

    # --- Pipeline ---
    max_validation_attempts: int = Field(3, ge=1, le=10)
    # --- Simulation par vidéo (vision) ---
    vision_conf: float = Field(0.35, ge=0.05, le=0.95)
    vision_allow_download: bool = False
    video_max_seconds: int = Field(60, ge=1, le=3600)
    video_max_mb: int = Field(300, ge=1)

    review_token: SecretStr | None = Field(default=None, min_length=1)
    hitl_policy: Literal["conditional", "always"] = "conditional"  # conditional | always
    hitl_min_asil: str = "C"  # seuil d'escalade vers l'humain
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def resolved_llm_provider(self) -> str:
        if self.llm_provider != "auto":
            return self.llm_provider
        return "litellm" if any(os.getenv(k) for k in _KEYS) else "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
