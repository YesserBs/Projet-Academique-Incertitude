import asyncio
import json
import math
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

import httpx
from dotenv import load_dotenv

from regroupement import SEUIL_DEFAUT, regrouper
from services.llm_client import LLMProviderError, PROVIDERS, ask_llm

BASE_DIR = Path(__file__).resolve().parent
SUPPORTED_PROVIDERS = ("groq", "openrouter")
MODEL_ENV_VARS = {
    "groq": "GROQ_MODEL",
    "openrouter": "OPENROUTER_DEFAULT_MODEL",
}
MAX_MESSAGE_LENGTH = 6000
MAX_RESPONSES = 10
DEFAULT_TEMPERATURE = 0.2
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"


def default_model(provider: str) -> str:
    env_var = MODEL_ENV_VARS[provider]
    return os.getenv(env_var, "").strip() or PROVIDERS[provider].default_model


def list_openrouter_models() -> list[dict[str, str]]:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        raise LLMProviderError(
            "Clé API manquante pour OpenRouter (variable OPENROUTER_API_KEY absente du .env)."
        )

    try:
        response = httpx.get(
            OPENROUTER_MODELS_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "IncertitudeLLM/1.0",
            },
            timeout=httpx.Timeout(30.0),
        )
    except httpx.TimeoutException as exc:
        raise LLMProviderError("Délai dépassé lors du chargement du catalogue OpenRouter.") from exc
    except httpx.NetworkError as exc:
        raise LLMProviderError("Catalogue OpenRouter inaccessible.") from exc
    except httpx.HTTPError as exc:
        raise LLMProviderError(f"Erreur HTTP inattendue avec OpenRouter : {exc}") from exc

    if response.status_code in (401, 403):
        raise LLMProviderError("OpenRouter a refusé la clé API.")
    if response.status_code == 429:
        raise LLMProviderError("Quota ou limite de requêtes dépassée sur OpenRouter (429).")
    if response.status_code >= 500:
        raise LLMProviderError(
            f"OpenRouter rencontre un problème temporaire ({response.status_code})."
        )
    if not response.is_success:
        raise LLMProviderError(
            f"Erreur {response.status_code} retournée par OpenRouter."
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise LLMProviderError(
            "Format de catalogue inattendu reçu de OpenRouter."
        ) from exc
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise LLMProviderError("Format de catalogue inattendu reçu de OpenRouter.")

    models = []
    for item in data["data"]:
        if not isinstance(item, dict):
            continue
        model_id = item.get("id")
        if not isinstance(model_id, str) or not model_id:
            continue
        modality = item.get("architecture", {})
        modality = modality.get("modality", "") if isinstance(modality, dict) else ""
        if "embed" in model_id.lower() or "embedding" in str(modality).lower():
            continue
        name = item.get("name")
        models.append({"id": model_id, "name": name if isinstance(name, str) and name else model_id})
    return models


def validate_payload(payload: object) -> str:
    if not isinstance(payload, dict):
        raise ValueError("Corps JSON invalide.")
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("Le message est obligatoire.")
    message = message.strip()
    if len(message) > MAX_MESSAGE_LENGTH:
        raise ValueError(
            f"Le message ne peut pas dépasser {MAX_MESSAGE_LENGTH} caractères."
        )
    return message


def validate_responses(payload: object) -> list[str]:
    if not isinstance(payload, dict):
        raise ValueError("Corps JSON invalide.")
    responses = payload.get("responses")
    if (
        not isinstance(responses, list)
        or not responses
        or len(responses) > MAX_RESPONSES
        or any(not isinstance(response, str) or not response.strip() for response in responses)
    ):
        raise ValueError("La liste des réponses est invalide.")
    return responses


def group_responses(responses: list[str]) -> dict:
    indexed_responses = list(enumerate(responses, start=1))
    groups = regrouper(indexed_responses)
    result_groups = [
        {
            "title": f"Groupe {index}",
            "response_indices": [number for number, _ in group],
        }
        for index, group in enumerate(groups, start=1)
    ]
    majority_count = max(len(group["response_indices"]) for group in result_groups)
    confidence = math.floor(majority_count / len(responses) * 100 + 0.5)
    return {
        "algorithm": "jaccard-connected-components",
        "threshold": SEUIL_DEFAUT,
        "groups": result_groups,
        "majority_count": majority_count,
        "confidence": confidence,
    }


def _resolve_provider(payload: dict) -> str:
    provider = payload.get("provider", "")
    if not isinstance(provider, str):
        raise ValueError("Fournisseur inconnu.")
    provider = provider.strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Fournisseur inconnu : {provider}")
    return provider


def _resolve_temperature(value: object) -> float:
    if isinstance(value, bool):
        raise ValueError("La température est invalide.")
    try:
        temperature = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("La température est invalide.") from exc
    if not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError("La température doit être comprise entre 0 et 2.")
    return temperature


class AppHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR / "frontend"), **kwargs)

    def do_GET(self):
        route = urlsplit(self.path).path
        if route == "/api/config":
            self.send_json(
                {
                    "providers": {
                        provider: bool(
                            (os.getenv(PROVIDERS[provider].env_var or "") or "").strip()
                        )
                        for provider in SUPPORTED_PROVIDERS
                    },
                    "groqModel": default_model("groq"),
                    "openrouterDefaultModel": default_model("openrouter"),
                }
            )
            return
        if route == "/api/models":
            try:
                self.send_json({"models": list_openrouter_models()})
            except LLMProviderError as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
            return
        if route.startswith("/api/"):
            self.send_json({"error": "Route non trouvée."}, HTTPStatus.NOT_FOUND)
            return
        super().do_GET()

    def do_POST(self):
        try:
            payload = self._read_json()
            route = urlsplit(self.path).path
            if route == "/api/chat":
                message = validate_payload(payload)
                provider = _resolve_provider(payload)
                model = payload.get("model")
                if model is not None and not isinstance(model, str):
                    raise ValueError("Le modèle est invalide.")
                model = model.strip() if isinstance(model, str) else ""
                temperature = _resolve_temperature(
                    payload.get("temperature", DEFAULT_TEMPERATURE)
                )
                answer = asyncio.run(
                    ask_llm(
                        message,
                        provider=provider,
                        model=model or default_model(provider),
                        temperature=temperature,
                    )
                )
                self.send_json({"answer": answer})
                return

            if route == "/api/group":
                responses = validate_responses(payload)
                self.send_json(group_responses(responses))
                return

            if route == "/api/analyze":
                responses = validate_responses(payload)
                prompt = json.dumps(responses, ensure_ascii=False)
                system_prompt = (
                    "Examine toutes les réponses et identifie le groupe qui exprime "
                    "le plus souvent approximativement la même idée ou conclusion. "
                    "Tiens compte du sens et pas seulement des mots employés. "
                    "Compte chaque réponse une seule fois. Commence par un entier "
                    "seul sur la première ligne : le nombre de réponses du groupe "
                    "majoritaire. Sur les lignes suivantes, explique brièvement en "
                    "français ce que tu observes et si l'utilisateur doit se méfier. "
                    "Ne mets aucun titre Markdown et ne répète pas le nombre ailleurs."
                )
                analysis = asyncio.run(
                    ask_llm(
                        prompt,
                        provider="groq",
                        model=default_model("groq"),
                        system_prompt=system_prompt,
                        temperature=DEFAULT_TEMPERATURE,
                    )
                )
                self.send_json({"analysis": analysis})
                return

            self.send_json({"error": "Route non trouvée."}, HTTPStatus.NOT_FOUND)
        except (json.JSONDecodeError, UnicodeDecodeError):
            self.send_json({"error": "Corps JSON invalide."}, HTTPStatus.BAD_REQUEST)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except LLMProviderError as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)

    def _read_json(self):
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Corps JSON invalide.") from exc
        if content_length < 0:
            raise ValueError("Corps JSON invalide.")
        return json.loads(self.rfile.read(content_length).decode("utf-8"))

    def send_head(self):
        path = unquote(urlsplit(self.path).path)
        if any(
            part.startswith(".") and part not in {".", ".."}
            for part in PurePosixPath(path).parts
        ):
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return None
        return super().send_head()

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    load_dotenv(BASE_DIR / ".env")
    port = int(os.getenv("PORT", "8765"))
    address = ("127.0.0.1", port)
    with ThreadingHTTPServer(address, AppHandler) as httpd:
        print(f"IncertitudeLLM disponible sur http://{address[0]}:{httpd.server_port}")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
