from __future__ import annotations

import json
import os
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request

BASE_DIR = Path(__file__).resolve().parent
MAX_MESSAGE_LENGTH = 6000
MAX_RESPONSES = 10


def load_dotenv() -> None:
    path = BASE_DIR / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def provider_config(provider: str) -> tuple[str, str, str]:
    if provider == "groq":
        return (
            os.getenv("GROQ_API_KEY", "").strip(),
            "https://api.groq.com/openai/v1/chat/completions",
            os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
        )
    if provider == "openrouter":
        return (
            os.getenv("OPENROUTER_API_KEY", "").strip(),
            "https://openrouter.ai/api/v1/chat/completions",
            os.getenv("OPENROUTER_DEFAULT_MODEL", "openai/gpt-oss-20b"),
        )
    raise ValueError("Fournisseur inconnu.")


def provider_error(exc: error.HTTPError, provider: str) -> RuntimeError:
    details = exc.read().decode("utf-8", errors="replace")
    if exc.code == HTTPStatus.TOO_MANY_REQUESTS:
        return RuntimeError(f"{provider} limite temporairement les requêtes (429).")
    try:
        message = json.loads(details).get("error", {}).get("message", details[:300])
    except (json.JSONDecodeError, AttributeError):
        message = details[:300]
    return RuntimeError(f"{provider} a refusé la requête ({exc.code}) : {message}")


def response_text(result: dict, provider: str) -> str:
    try:
        message = result["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"Réponse inattendue de {provider}.") from exc

    content = message.get("content")
    if isinstance(content, str) and content.strip():
        return content.strip()
    if isinstance(content, list):
        parts = [
            part.get("text", "").strip()
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        if any(parts):
            return "\n".join(part for part in parts if part)

    # Certains modèles de raisonnement renvoient le texte dans ce champ
    # lorsque la limite de tokens est atteinte avant la réponse finale.
    reasoning = message.get("reasoning")
    if isinstance(reasoning, str) and reasoning.strip():
        return reasoning.strip()
    if isinstance(reasoning, list):
        parts = [
            part.get("text", "").strip()
            for part in reasoning
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        ]
        if any(parts):
            return "\n".join(part for part in parts if part)

    finish_reason = result.get("choices", [{}])[0].get("finish_reason", "inconnu")
    raise RuntimeError(
        f"{provider} a renvoyé une réponse vide (fin : {finish_reason}). "
        "Essayez un autre modèle ou une température différente."
    )


def chat(provider: str, model: str, message: str, temperature: float = 0.2, system: str | None = None) -> str:
    api_key, endpoint, default_model = provider_config(provider)
    if not api_key:
        raise RuntimeError(f"La clé {provider.upper()} est absente du fichier .env.")
    messages = ([{"role": "system", "content": system}] if system else [])
    messages.append({"role": "user", "content": message})
    payload = json.dumps({
        "model": model or default_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 1000,
        "stream": False,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "User-Agent": "IncertitudeLLM/1.0",
    }
    if provider == "openrouter":
        headers.update({"HTTP-Referer": "http://127.0.0.1", "X-Title": "IncertitudeLLM"})
    try:
        req = request.Request(endpoint, data=payload, headers=headers, method="POST")
        with request.urlopen(req, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        raise provider_error(exc, provider) from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"{provider} ne répond pas. Vérifiez votre connexion.") from exc
    return response_text(result, provider)


def openrouter_models() -> list[dict[str, str]]:
    api_key, _, _ = provider_config("openrouter")
    if not api_key:
        raise RuntimeError("La clé OPENROUTER_API_KEY est absente du fichier .env.")
    req = request.Request(
        "https://openrouter.ai/api/v1/models",
        headers={"Authorization": f"Bearer {api_key}", "User-Agent": "IncertitudeLLM-Retro/1.0"},
    )
    try:
        with request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8")).get("data", [])
    except error.HTTPError as exc:
        raise provider_error(exc, "OpenRouter") from exc
    except (error.URLError, TimeoutError) as exc:
        raise RuntimeError("Le catalogue OpenRouter est inaccessible.") from exc
    return [
        {"id": item["id"], "name": item.get("name") or item["id"]}
        for item in data
        if isinstance(item, dict) and item.get("id") and "embed" not in item["id"].lower()
    ]


def validate_message(payload: dict) -> str:
    message = str(payload.get("message", "")).strip()
    if not message:
        raise ValueError("La question est obligatoire.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise ValueError(f"La question ne peut pas dépasser {MAX_MESSAGE_LENGTH} caractères.")
    return message


class RequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(BASE_DIR), **kwargs)

    def do_GET(self):
        if self.path == "/api/config":
            self.send_json({
                "providers": {
                    "groq": bool(os.getenv("GROQ_API_KEY")),
                    "openrouter": bool(os.getenv("OPENROUTER_API_KEY")),
                },
                "groqModel": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                "openrouterDefaultModel": os.getenv("OPENROUTER_DEFAULT_MODEL", "openai/gpt-oss-20b"),
            })
        elif self.path == "/api/models":
            try:
                self.send_json({"models": openrouter_models()})
            except RuntimeError as exc:
                self.send_json({"error": str(exc)}, HTTPStatus.BAD_GATEWAY)
        else:
            super().do_GET()

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if self.path == "/api/chat":
                message = validate_message(payload)
                provider = str(payload.get("provider", "")).strip()
                _, _, default_model = provider_config(provider)
                model = str(payload.get("model", "")).strip() or default_model
                temperature = float(payload.get("temperature", 0.2))
                if not 0 <= temperature <= 2:
                    raise ValueError("La température doit être comprise entre 0 et 2.")
                self.send_json({"answer": chat(provider, model, message, temperature)})
            else:
                self.send_json({"error": "Route non trouvée."}, HTTPStatus.NOT_FOUND)
        except json.JSONDecodeError:
            self.send_json({"error": "Corps JSON invalide."}, HTTPStatus.BAD_REQUEST)
        except (ValueError, RuntimeError) as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST if isinstance(exc, ValueError) else HTTPStatus.BAD_GATEWAY)

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    load_dotenv()
    port = int(os.getenv("PORT", "8766"))
    print(f"Site disponible sur http://127.0.0.1:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), RequestHandler).serve_forever()
