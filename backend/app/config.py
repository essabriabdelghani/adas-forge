"""Configuration centralisée (variables d'environnement / fichier .env)."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()  # exporte aussi les clés API vers os.environ pour LiteLLM

_KEYS = ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "OPENAI_API_KEY", "AZURE_API_KEY")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- LLM (via LiteLLM : changer de fournisseur = changer une variable) ---
    llm_provider: str = "auto"  # auto | litellm | mock
    llm_model: str = "gemini/gemini-2.0-flash"
    llm_fallback_model: str = "groq/llama-3.3-70b-versatile"
    llm_temperature: float = 0.2
    llm_timeout_s: int = 60

    # --- Embeddings pour la mémoire long terme ---
    embedding_provider: str = "hash"  # hash (offline, 0 dépendance) | litellm
    embedding_model: str = "gemini/text-embedding-004"

    # --- Stockage ---
    data_dir: str = "data"
    checkpoint_backend: str = "sqlite"  # sqlite | memory  (mémoire court terme)

    # --- Pipeline ---
    max_validation_attempts: int = 3
    # --- Simulation par vidéo (vision) ---
    vision_model_url: str = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx"
    vision_model_file: str = "yolox_tiny.onnx"
    vision_model_accurate_url: str = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx"
    vision_model_accurate_file: str = "yolox_s.onnx"
    vision_conf: float = 0.35
    video_max_seconds: int = 60
    video_max_mb: int = 300

    hitl_policy: str = "conditional"  # conditional | always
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
