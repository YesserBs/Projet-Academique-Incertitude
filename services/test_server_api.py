import json
import threading
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from urllib import error, request
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

import server
from services.llm_client import LLMProviderError

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"


@pytest.fixture
def api_server(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "BASE_DIR", tmp_path)
    frontend_dir = tmp_path / "frontend"
    frontend_dir.mkdir()
    (frontend_dir / "index.html").write_text("<html>app</html>", encoding="utf-8")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.AppHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join()


def send_request(base_url, path, payload=None, raw_body=None):
    body = raw_body
    headers = {}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = request.Request(
        base_url + path,
        data=body,
        headers=headers,
        method="POST" if body is not None else "GET",
    )
    try:
        with request.urlopen(req) as response:
            return response.status, response.headers, response.read()
    except error.HTTPError as exc:
        try:
            return exc.code, exc.headers, exc.read()
        finally:
            exc.close()


def send_json(base_url, path, payload=None, raw_body=None):
    status, headers, body = send_request(base_url, path, payload, raw_body)
    return status, headers, json.loads(body.decode("utf-8"))


@respx.mock
def test_list_openrouter_models_filters_non_chat_models(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    route = respx.get(OPENROUTER_MODELS_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "data": [
                    {"id": "vendor/chat", "name": "Chat model"},
                    {"id": "vendor/embed-v1", "name": "Embedding model"},
                    {
                        "id": "vendor/vector",
                        "architecture": {"modality": "text-embedding"},
                    },
                    {"id": "vendor/no-name"},
                    {"name": "missing id"},
                    "invalid item",
                ]
            },
        )
    )

    assert server.list_openrouter_models() == [
        {"id": "vendor/chat", "name": "Chat model"},
        {"id": "vendor/no-name", "name": "vendor/no-name"},
    ]
    assert route.calls[0].request.headers["Authorization"] == "Bearer router-key"


@respx.mock
def test_list_openrouter_models_reports_missing_key_and_network_error(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(LLMProviderError, match="OPENROUTER_API_KEY"):
        server.list_openrouter_models()

    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    respx.get(OPENROUTER_MODELS_URL).mock(
        side_effect=httpx.ConnectError("offline")
    )
    with pytest.raises(LLMProviderError, match="Catalogue OpenRouter inaccessible"):
        server.list_openrouter_models()


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, "a refusé la clé"),
        (429, "limite de requêtes"),
        (503, "problème temporaire"),
    ],
)
@respx.mock
def test_list_openrouter_models_maps_http_errors(
    monkeypatch, status_code, message
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    respx.get(OPENROUTER_MODELS_URL).mock(return_value=httpx.Response(status_code))

    with pytest.raises(LLMProviderError, match=message):
        server.list_openrouter_models()


def test_get_config_exposes_provider_status_and_configured_models(
    api_server, monkeypatch
):
    monkeypatch.setenv("GROQ_API_KEY", "groq-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.setenv("GROQ_MODEL", "groq-model")
    monkeypatch.setenv("OPENROUTER_DEFAULT_MODEL", "router-model")

    status, _, result = send_json(api_server, "/api/config")

    assert status == HTTPStatus.OK
    assert result == {
        "providers": {"groq": True, "openrouter": False},
        "groqModel": "groq-model",
        "openrouterDefaultModel": "router-model",
    }


def test_get_config_reports_missing_keys_without_failing(api_server, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    monkeypatch.delenv("OPENROUTER_DEFAULT_MODEL", raising=False)

    status, _, result = send_json(api_server, "/api/config")

    assert status == HTTPStatus.OK
    assert result["providers"] == {"groq": False, "openrouter": False}
    assert result["groqModel"] == "openai/gpt-oss-20b"
    assert result["openrouterDefaultModel"] == "openai/gpt-oss-20b"


def test_get_models_returns_catalog_and_maps_provider_errors(api_server, monkeypatch):
    models = [{"id": "vendor/chat", "name": "Chat model"}]
    monkeypatch.setattr(server, "list_openrouter_models", lambda: models)

    status, _, result = send_json(api_server, "/api/models")

    assert status == HTTPStatus.OK
    assert result == {"models": models}

    def raise_provider_error():
        raise LLMProviderError("catalogue indisponible")

    monkeypatch.setattr(server, "list_openrouter_models", raise_provider_error)
    status, _, result = send_json(api_server, "/api/models")

    assert status == HTTPStatus.BAD_GATEWAY
    assert result == {"error": "catalogue indisponible"}


def test_static_application_is_served_but_dotenv_is_not(api_server, tmp_path):
    (tmp_path / "frontend" / "app.js").write_text(
        "document.documentElement.dataset.loaded = 'yes';", encoding="utf-8"
    )
    (tmp_path / "frontend" / "styles.css").write_text(
        "body { color: black; }", encoding="utf-8"
    )
    (tmp_path / "frontend" / ".env").write_text(
        "API_KEY=never-serve-this", encoding="utf-8"
    )

    status, headers, body = send_request(api_server, "/")
    assert status == HTTPStatus.OK
    assert "text/html" in headers["Content-Type"]
    assert b"<html>" in body

    status, _, body = send_request(api_server, "/app.js")
    assert status == HTTPStatus.OK
    assert b"dataset.loaded" in body

    status, _, body = send_request(api_server, "/styles.css")
    assert status == HTTPStatus.OK
    assert b"color: black" in body

    status, _, body = send_request(api_server, "/.env")
    assert status == HTTPStatus.NOT_FOUND
    assert b"never-serve-this" not in body


def test_post_chat_uses_client_with_validated_options(api_server, monkeypatch):
    ask_llm = AsyncMock(return_value="answer")
    monkeypatch.setattr(server, "ask_llm", ask_llm)
    payload = {
        "provider": "groq",
        "model": "chosen-model",
        "message": "  question  ",
        "temperature": 0.8,
    }

    status, _, result = send_json(api_server, "/api/chat", payload)

    assert status == HTTPStatus.OK
    assert result == {"answer": "answer"}
    ask_llm.assert_awaited_once_with(
        "question",
        provider="groq",
        model="chosen-model",
        temperature=0.8,
    )


def test_post_chat_uses_provider_default_model(api_server, monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "configured-model")
    ask_llm = AsyncMock(return_value="answer")
    monkeypatch.setattr(server, "ask_llm", ask_llm)

    status, _, result = send_json(
        api_server,
        "/api/chat",
        {"provider": "groq", "message": "question"},
    )

    assert status == HTTPStatus.OK
    assert result == {"answer": "answer"}
    ask_llm.assert_awaited_once_with(
        "question",
        provider="groq",
        model="configured-model",
        temperature=0.2,
    )


def test_post_chat_uses_openrouter_default_model(api_server, monkeypatch):
    monkeypatch.setenv("OPENROUTER_DEFAULT_MODEL", "router-model")
    ask_llm = AsyncMock(return_value="answer")
    monkeypatch.setattr(server, "ask_llm", ask_llm)

    status, _, result = send_json(
        api_server,
        "/api/chat",
        {"provider": "openrouter", "message": "question"},
    )

    assert status == HTTPStatus.OK
    assert result == {"answer": "answer"}
    ask_llm.assert_awaited_once_with(
        "question",
        provider="openrouter",
        model="router-model",
        temperature=0.2,
    )


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({}, "message"),
        ({"provider": "unknown", "message": "question"}, "Fournisseur inconnu"),
        ({"provider": "ollama", "message": "question"}, "Fournisseur inconnu"),
        (
            {"provider": "groq", "message": "question", "temperature": "hot"},
            "température",
        ),
        (
            {"provider": "groq", "message": "question", "temperature": -0.1},
            "température",
        ),
        (
            {"provider": "groq", "message": "x" * 6001},
            "dépasser",
        ),
    ],
)
def test_post_chat_rejects_invalid_input(api_server, payload, message):
    status, _, result = send_json(api_server, "/api/chat", payload)

    assert status == HTTPStatus.BAD_REQUEST
    assert message.lower() in result["error"].lower()


def test_post_chat_maps_llm_provider_errors(api_server, monkeypatch):
    ask_llm = AsyncMock(side_effect=LLMProviderError("fournisseur indisponible"))
    monkeypatch.setattr(server, "ask_llm", ask_llm)

    status, _, result = send_json(
        api_server,
        "/api/chat",
        {"provider": "groq", "message": "question"},
    )

    assert status == HTTPStatus.BAD_GATEWAY
    assert result == {"error": "fournisseur indisponible"}


def test_post_group_returns_majority_and_response_indices(api_server, monkeypatch):
    ask_llm = AsyncMock()
    monkeypatch.setattr(server, "ask_llm", ask_llm)
    responses = [
        "Canberra est la capitale",
        "C'est Canberra",
        "Sydney",
    ]

    status, _, result = send_json(
        api_server, "/api/group", {"responses": responses}
    )

    assert status == HTTPStatus.OK
    assert [group["response_indices"] for group in result["groups"]] == [[1, 2], [3]]
    assert result["majority_count"] == 2
    assert result["confidence"] == 67
    ask_llm.assert_not_awaited()


@pytest.mark.parametrize(
    "responses",
    [
        None,
        {},
        [],
        ["answer"] * 11,
        ["answer", 1],
        ["  "],
    ],
)
def test_post_group_rejects_invalid_responses(api_server, responses):
    status, _, result = send_json(
        api_server, "/api/group", {"responses": responses}
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert "liste des réponses" in result["error"]


def test_post_analyze_uses_groq_and_returns_analysis(api_server, monkeypatch):
    monkeypatch.setenv("GROQ_MODEL", "analysis-model")
    ask_llm = AsyncMock(return_value="2\nRéponses cohérentes.")
    monkeypatch.setattr(server, "ask_llm", ask_llm)
    responses = ["answer one", "answer two"]

    status, _, result = send_json(
        api_server, "/api/analyze", {"responses": responses}
    )

    assert status == HTTPStatus.OK
    assert result == {"analysis": "2\nRéponses cohérentes."}
    args, kwargs = ask_llm.await_args
    assert args[0] == json.dumps(responses, ensure_ascii=False)
    assert kwargs["provider"] == "groq"
    assert kwargs["model"] == "analysis-model"
    assert kwargs["temperature"] == 0.2


def test_post_analyze_maps_llm_provider_errors(api_server, monkeypatch):
    ask_llm = AsyncMock(side_effect=LLMProviderError("analyse indisponible"))
    monkeypatch.setattr(server, "ask_llm", ask_llm)

    status, _, result = send_json(
        api_server, "/api/analyze", {"responses": ["answer"]}
    )

    assert status == HTTPStatus.BAD_GATEWAY
    assert result == {"error": "analyse indisponible"}


@pytest.mark.parametrize(
    "responses",
    [None, {}, [], ["answer"] * 11],
)
def test_post_analyze_rejects_invalid_responses(api_server, responses):
    status, _, result = send_json(
        api_server, "/api/analyze", {"responses": responses}
    )

    assert status == HTTPStatus.BAD_REQUEST
    assert "liste des réponses" in result["error"]


def test_api_rejects_malformed_json_and_unknown_routes(api_server):
    status, _, result = send_json(api_server, "/api/chat", raw_body=b"{")
    assert status == HTTPStatus.BAD_REQUEST
    assert result["error"]

    status, _, result = send_json(
        api_server, "/api/missing", {"value": "ignored"}
    )
    assert status == HTTPStatus.NOT_FOUND
    assert result["error"]
