import os
from dataclasses import dataclass
from typing import Any
import httpx
from dotenv import load_dotenv

# Charge automatiquement le fichier .env au démarrage du module
load_dotenv()


class LLMProviderError(Exception):
    """Erreur métier claire remontée aux routes /api/chat et /api/analyze."""
    pass


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    default_model: str
    env_var: str | None = None
    requires_api_key: bool = True
    extra_headers: dict[str, str] | None = None


PROVIDERS: dict[str, ProviderConfig] = {
    "groq": ProviderConfig(
        name="Groq",
        base_url="https://api.groq.com/openai/v1/chat/completions",
        default_model="llama-3.3-70b-versatile",
        env_var="GROQ_API_KEY",
    ),
    "openrouter": ProviderConfig(
        name="OpenRouter",
        base_url="https://openrouter.ai/api/v1/chat/completions",
        default_model="meta-llama/llama-3.3-70b-instruct",
        env_var="OPENROUTER_API_KEY",
        extra_headers={
            "HTTP-Referer": "https://ton-app.local",
            "X-Title": "Mon Application",
        },
    ),
    # Prêt pour Ollama plus tard (sans clé obligatoire) :
    # "ollama": ProviderConfig(
    #     name="Ollama",
    #     base_url="http://localhost:11434/v1/chat/completions",
    #     default_model="llama3.2",
    #     env_var="OLLAMA_API_KEY",
    #     requires_api_key=False,
    # ),
}


def _resolve_api_key(config: ProviderConfig, override_key: str | None) -> str | None:
    """Récupère la clé passée en argument ou celle définie dans le .env."""
    key = override_key if override_key is not None else (
        os.getenv(config.env_var) if config.env_var else None
    )

    if config.requires_api_key and (not key or not key.strip()):
        raise LLMProviderError(
            f"Clé API manquante pour {config.name} (variable {config.env_var} absente du .env)."
        )

    return key.strip() if key else None


async def ask_llm(
    prompt: str,
    provider: str,
    model: str | None = None,
    system_prompt: str | None = None,
    api_key: str | None = None,
    timeout_seconds: float = 45.0,
) -> str:
    """
    Envoie une question au fournisseur choisi en chargeant la clé depuis .env
    (ou depuis api_key si fourni explicitement).
    """
    config = PROVIDERS.get(provider.lower())
    if not config:
        raise LLMProviderError(f"Fournisseur inconnu : {provider}")

    resolved_key = _resolve_api_key(config, api_key)

    headers: dict[str, str] = {"Content-Type": "application/json"}
    if resolved_key:
        headers["Authorization"] = f"Bearer {resolved_key}"
    if config.extra_headers:
        headers.update(config.extra_headers)

    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload: dict[str, Any] = {
        "model": model or config.default_model,
        "messages": messages,
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
            response = await client.post(config.base_url, headers=headers, json=payload)

    except httpx.TimeoutException as exc:
        raise LLMProviderError(
            f"Délai dépassé après {int(timeout_seconds)} s ({config.name})."
        ) from exc
    except httpx.NetworkError as exc:
        raise LLMProviderError(
            f"Erreur réseau : impossible de joindre {config.name}."
        ) from exc
    except httpx.HTTPError as exc:
        raise LLMProviderError(
            f"Erreur HTTP inattendue avec {config.name} : {exc}"
        ) from exc

    if response.status_code in (401, 403):
        raise LLMProviderError(f"{config.name} a refusé la clé API.")

    if response.status_code == 429:
        raise LLMProviderError(
            f"Quota ou limite de requêtes dépassée sur {config.name} (429)."
        )

    if response.status_code in (404, 410):
        raise LLMProviderError("Modèle indisponible.")

    if response.status_code == 400:
        error_msg = _extract_error_message(response).lower()
        if any(kw in error_msg for kw in ("model", "decommissioned", "not found", "does not exist")):
            raise LLMProviderError("Modèle indisponible.")
        raise LLMProviderError(f"Requête invalide envoyée à {config.name} : {error_msg}")

    if response.status_code >= 500:
        raise LLMProviderError(
            f"Le serveur {config.name} rencontre un problème temporaire ({response.status_code})."
        )

    if not response.is_success:
        raise LLMProviderError(
            f"Erreur {response.status_code} retournée par {config.name}."
        )

    try:
        data = response.json()
        return data["choices"][0]["message"]["content"].strip()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMProviderError(
            f"Format de réponse inattendu reçu de {config.name}."
        ) from exc


def _extract_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data.get("error"), dict):
            return str(data["error"].get("message", ""))
        return str(data.get("error", ""))
    except ValueError:
        return response.text
    