"""Sonde de connexion minimale pour Groq et OpenRouter (V0.1, étape 1).

Volontairement sans dépendance HTTP externe (urllib de la stdlib) : le cahier des
charges demande de limiter les dépendances. Ce code est un prototype jetable ;
il sera remplacé par les adaptateurs de l'étape 2 (backend/providers/).

Les deux fournisseurs exposent une API compatible « OpenAI chat completions ».
"""
from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

PROVIDERS = {
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "key_env": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_DEFAULT_MODEL",
    },
}

# Codes d'erreur normalisés (réutilisés à l'étape 2)
MISSING_KEY = "missing_key"
AUTH = "auth_error"
MODEL_NOT_FOUND = "model_not_found"
RATE_LIMIT = "rate_limit"
TIMEOUT = "timeout"
NETWORK = "network_error"
BAD_RESPONSE = "bad_response"
PROVIDER_ERROR = "provider_error"
BAD_REQUEST = "bad_request"
INSUFFICIENT_CREDITS = "insufficient_credits"


class ProbeError(Exception):
    """Erreur normalisée. Le message ne contient jamais la clé API."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ProbeResult:
    provider: str
    model: str
    answer: str
    duration_s: float


def _redact(text: str, secret: str | None) -> str:
    if secret and secret in text:
        text = text.replace(secret, "***")
    return text[:300]


def _provider_message(body: bytes, secret: str | None) -> str:
    """Extrait le message d'erreur du fournisseur, sans jamais exposer la clé."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        err = data.get("error")
        msg = err.get("message") if isinstance(err, dict) else err
        return _redact(str(msg or ""), secret)
    except (ValueError, AttributeError):
        return ""


def _map_http_error(status: int, detail: str) -> ProbeError:
    suffix = f" ({detail})" if detail else ""
    if status in (401, 403):
        return ProbeError(AUTH, f"Clé API invalide ou accès refusé{suffix}")
    if status == 402:
        return ProbeError(INSUFFICIENT_CREDITS,
                          f"Crédits insuffisants : modèle payant ou compte sans crédits{suffix}")
    if status == 404:
        return ProbeError(MODEL_NOT_FOUND, f"Modèle ou ressource introuvable{suffix}")
    if status == 429:
        return ProbeError(RATE_LIMIT, f"Quota ou limite de débit atteint{suffix}")
    if status in (400, 422):
        return ProbeError(BAD_REQUEST, f"Requête refusée par le fournisseur{suffix}")
    if status >= 500:
        return ProbeError(PROVIDER_ERROR, f"Erreur côté fournisseur (HTTP {status})")
    return ProbeError(PROVIDER_ERROR, f"Réponse HTTP inattendue {status}{suffix}")


def chat(url: str, api_key: str | None, model: str, prompt: str,
         timeout: float = 45.0, provider: str = "?") -> ProbeResult:
    """Envoie un prompt et renvoie le texte de la réponse, ou lève ProbeError."""
    if not api_key:
        raise ProbeError(MISSING_KEY, "Clé API absente (vérifier le fichier .env)")
    if not model:
        raise ProbeError(BAD_REQUEST, "Aucun modèle indiqué")

    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        # Certains frontaux (Cloudflare) rejettent le User-Agent par défaut de urllib.
        "User-Agent": "incertitude-llm/0.1",
    })

    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as e:
        raise _map_http_error(e.code, _provider_message(e.read(), api_key)) from None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            raise ProbeError(TIMEOUT, f"Délai dépassé ({timeout}s)") from None
        raise ProbeError(NETWORK, "Erreur réseau : fournisseur injoignable") from None
    except (socket.timeout, TimeoutError):
        raise ProbeError(TIMEOUT, f"Délai dépassé ({timeout}s)") from None
    except OSError:
        raise ProbeError(NETWORK, "Erreur réseau : fournisseur injoignable") from None
    duration = time.monotonic() - start

    try:
        data = json.loads(body)
        answer = data["choices"][0]["message"]["content"]
        used_model = data.get("model") or model
    except (ValueError, KeyError, IndexError, TypeError):
        raise ProbeError(BAD_RESPONSE, "Réponse du fournisseur mal formée") from None
    if not isinstance(answer, str) or not answer.strip():
        raise ProbeError(BAD_RESPONSE, "Réponse du fournisseur vide")
    return ProbeResult(provider, str(used_model), answer.strip(), duration)


def run_cli(provider_name: str, argv: list[str] | None = None) -> int:
    """Point d'entrée commun aux scripts test_groq.py / test_openrouter.py."""
    import argparse

    from dotenv import load_dotenv  # import tardif : les tests n'en ont pas besoin

    cfg = PROVIDERS[provider_name]
    ap = argparse.ArgumentParser(description=f"Test de connexion {provider_name}")
    ap.add_argument("--prompt", default="Réponds en une phrase : quelle est la capitale de la France ?")
    ap.add_argument("--model", help=f"défaut : variable {cfg['model_env']}")
    ap.add_argument("--timeout", type=float, help="secondes (défaut : LLM_TIMEOUT_SECONDS ou 45)")
    ap.add_argument("--api-key", help="clé à utiliser à la place du .env (pour tester une clé invalide)")
    args = ap.parse_args(argv)

    # .env à la racine du dépôt (ia/scripts/ -> ../../.env)
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    load_dotenv(os.path.join(root, ".env"))

    key = args.api_key if args.api_key is not None else os.getenv(cfg["key_env"])
    model = args.model or os.getenv(cfg["model_env"], "")
    timeout = args.timeout or float(os.getenv("LLM_TIMEOUT_SECONDS", "45"))

    try:
        r = chat(cfg["url"], key, model, args.prompt, timeout, provider_name)
    except ProbeError as e:
        print(f"[{provider_name}] ÉCHEC  code={e.code}  {e.message}")
        return 1
    print(f"[{provider_name}] OK  modèle={r.model}  durée={r.duration_s:.2f}s")
    print(r.answer)
    return 0
