"""PROPOSITION (non utilisée par providers/) — à remplacer par la configuration du back-end.

Lecture de la configuration depuis les variables d'environnement (.env).

Les clés API ne sortent jamais de ce module : `public_dict()` (destiné à
/api/config) ne contient que des booléens « configuré ou non ».
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_MODEL = "openai/gpt-oss-20b"  # exemple du cahier des charges, à confirmer
DEFAULT_PORT = 8765
DEFAULT_TIMEOUT = 45.0


class ConfigError(ValueError):
    """Variable d'environnement invalide (message sans secret)."""


@dataclass(frozen=True)
class Settings:
    groq_api_key: str | None = field(default=None, repr=False)
    openrouter_api_key: str | None = field(default=None, repr=False)
    groq_model: str = DEFAULT_MODEL
    openrouter_default_model: str = DEFAULT_MODEL
    port: int = DEFAULT_PORT
    timeout: float = DEFAULT_TIMEOUT

    def public_dict(self) -> dict:
        """Vue sans aucun secret, réutilisable par GET /api/config."""
        return {
            "providers": {
                "groq": {"configured": bool(self.groq_api_key),
                         "default_model": self.groq_model},
                "openrouter": {"configured": bool(self.openrouter_api_key),
                               "default_model": self.openrouter_default_model},
            },
            "timeout_seconds": self.timeout,
        }


def _clean(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def load_settings(env=None, dotenv_path: str | None = None) -> Settings:
    """Construit les réglages. `env` permet d'injecter un dict (tests)."""
    if env is None:
        if dotenv_path:
            try:
                from dotenv import load_dotenv
                load_dotenv(dotenv_path)
            except ImportError:
                pass
        env = os.environ

    try:
        port = int(_clean(env.get("PORT")) or DEFAULT_PORT)
    except ValueError:
        raise ConfigError("PORT doit être un entier") from None
    if not 1 <= port <= 65535:
        raise ConfigError("PORT doit être compris entre 1 et 65535")

    try:
        timeout = float(_clean(env.get("LLM_TIMEOUT_SECONDS")) or DEFAULT_TIMEOUT)
    except ValueError:
        raise ConfigError("LLM_TIMEOUT_SECONDS doit être un nombre") from None
    if timeout <= 0:
        raise ConfigError("LLM_TIMEOUT_SECONDS doit être strictement positif")

    return Settings(
        groq_api_key=_clean(env.get("GROQ_API_KEY")),
        openrouter_api_key=_clean(env.get("OPENROUTER_API_KEY")),
        groq_model=_clean(env.get("GROQ_MODEL")) or DEFAULT_MODEL,
        openrouter_default_model=_clean(env.get("OPENROUTER_DEFAULT_MODEL")) or DEFAULT_MODEL,
        port=port,
        timeout=timeout,
    )
