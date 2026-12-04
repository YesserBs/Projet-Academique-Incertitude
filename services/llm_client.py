import os
from dataclasses import dataclass
from math import isfinite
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
    base_url_env_var: str | None = None
    model_env_var: str | None = None
    timeout_seconds: float = 45.0
    timeout_env_var: str | None = None
    default_parameters: dict[str, Any] | None = None


PROVIDERS: dict[str, ProviderConfig] = {
    "groq": ProviderConfig(
        name="Groq",
        base_url="https://api.groq.com/openai/v1/chat/completions",
        default_model="openai/gpt-oss-20b",
        env_var="GROQ_API_KEY",
        timeout_env_var="LLM_TIMEOUT_SECONDS",
    ),
    "openrouter": ProviderConfig(
        name="OpenRouter",
        base_url="https://openrouter.ai/api/v1/chat/completions",
        default_model="openai/gpt-oss-20b",
        env_var="OPENROUTER_API_KEY",
        timeout_env_var="LLM_TIMEOUT_SECONDS",
        extra_headers={
            "HTTP-Referer": "https://ton-app.local",
            "X-Title": "Mon Application",
        },
    ),
    "ollama": ProviderConfig(
        name="Ollama",
        base_url="http://localhost:11434/v1/chat/completions",
        default_model="qwen3:1.7b-q4_K_M",
        requires_api_key=False,
        base_url_env_var="OLLAMA_BASE_URL",
        model_env_var="OLLAMA_MODEL",
        timeout_seconds=180.0,
        default_parameters={
            "stream": False,
            "temperature": 0.7,
            "top_p": 0.9,
            "max_tokens": 256,
            # Qwen3 : réserver le budget de sortie à la réponse finale.
            "reasoning_effort": "none",
        },
    ),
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
    timeout_seconds: float | None = None,
    *,
    temperature: float | None = None,
    top_p: float | None = None,
    max_tokens: int | None = None,
    seed: int | None = None,
    reasoning_effort: str | None = None,
) -> str:
    """
    Envoie une question au fournisseur choisi en chargeant la clé depuis .env
    (ou depuis api_key si fourni explicitement). Ollama ne nécessite pas de clé.

    Modèle : argument model > variable d'environnement > modèle du fournisseur.
    Les paramètres de génération fournis remplacent les valeurs du fournisseur.
    Un délai None utilise celui du fournisseur : 45 s pour le cloud, 180 s pour
    Ollama. Chaque appel crée ses propres messages, sans historique conservé.
    """
    config = PROVIDERS.get(provider.lower())
    if not config:
        raise LLMProviderError(f"Fournisseur inconnu : {provider}")

    resolved_key = _resolve_api_key(config, api_key)
    endpoint = (
        os.getenv(config.base_url_env_var) if config.base_url_env_var else None
    ) or config.base_url
    default_model = (
        os.getenv(config.model_env_var) if config.model_env_var else None
    ) or config.default_model
    if timeout_seconds is None:
        timeout_seconds = config.timeout_seconds
        configured_timeout = (
            os.getenv(config.timeout_env_var) if config.timeout_env_var else None
        )
        if configured_timeout and configured_timeout.strip():
            try:
                timeout_seconds = float(configured_timeout)
            except ValueError as exc:
                raise LLMProviderError(
                    f"Valeur invalide pour {config.timeout_env_var}."
                ) from exc
            if not isfinite(timeout_seconds) or timeout_seconds <= 0:
                raise LLMProviderError(
                    f"{config.timeout_env_var} doit être un nombre positif."
                )

    headers: dict[str, str] = {"Content-Type": "application/json"}
    if resolved_key:
        headers["Authorization"] = f"Bearer {resolved_key}"
    if config.extra_headers:
        headers.update(config.extra_headers)

    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    # Copier les paramètres pour garder la configuration du fournisseur intacte.
    payload: dict[str, Any] = {
        **(config.default_parameters or {}),
        "model": model or default_model,
        "messages": messages,
    }
    for key, value in {
        "temperature": temperature,
        "top_p": top_p,
        "max_tokens": max_tokens,
        "seed": seed,
        "reasoning_effort": reasoning_effort,
    }.items():
        if value is not None:
            payload[key] = value

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(timeout_seconds)) as client:
            response = await client.post(endpoint, headers=headers, json=payload)

    except httpx.TimeoutException as exc:
        raise LLMProviderError(
            f"Délai dépassé après {timeout_seconds:g} s ({config.name})."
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
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMProviderError(
            f"Format de réponse inattendu reçu de {config.name}."
        ) from exc
    if not isinstance(content, str) or not content.strip():
        raise LLMProviderError(f"Réponse vide ou invalide reçue de {config.name}.")
    return content.strip()


def _extract_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
        if isinstance(data.get("error"), dict):
            return str(data["error"].get("message", ""))
        return str(data.get("error", ""))
    except ValueError:
        return response.text
