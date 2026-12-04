import json

import httpx
import pytest
import respx
from llm_client import LLMProviderError, ask_llm

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434/v1/chat/completions"


@pytest.mark.asyncio
@respx.mock
async def test_ask_llm_loads_key_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_from_env")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    route = respx.post(GROQ_URL).mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Réponse OK"}}]},
        )
    )

    result = await ask_llm("Salut", provider="groq")

    assert result == "Réponse OK"
    assert route.calls[0].request.headers["Authorization"] == "Bearer gsk_from_env"
    assert json.loads(route.calls[0].request.content) == {
        "model": "openai/gpt-oss-20b",
        "messages": [{"role": "user", "content": "Salut"}],
    }


@pytest.mark.asyncio
async def test_ask_llm_missing_env_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)

    with pytest.raises(LLMProviderError, match="GROQ_API_KEY absente du .env"):
        await ask_llm("Salut", provider="groq")


@pytest.mark.asyncio
@respx.mock
async def test_ask_llm_invalid_api_key(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-invalid")
    respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(401))

    with pytest.raises(LLMProviderError, match="a refusé la clé"):
        await ask_llm("Salut", provider="openrouter")


@pytest.mark.asyncio
@respx.mock
async def test_ask_llm_model_unavailable(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_valid")
    respx.post(GROQ_URL).mock(
        return_value=httpx.Response(
            400,
            json={"error": {"message": "The model `llama3-8b-8192` has been decommissioned"}},
        )
    )

    with pytest.raises(LLMProviderError, match="Modèle indisponible"):
        await ask_llm("Salut", provider="groq", model="llama3-8b-8192")


@pytest.mark.asyncio
@respx.mock
async def test_ask_llm_timeout_45s(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_valid")
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    respx.post(GROQ_URL).mock(side_effect=httpx.ReadTimeout("Timeout"))

    with pytest.raises(LLMProviderError, match="Délai dépassé après 45 s"):
        await ask_llm("Salut", provider="groq")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("provider, endpoint", [("groq", GROQ_URL), ("openrouter", OPENROUTER_URL)])
async def test_existing_positional_arguments(provider, endpoint, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "env-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "env-key")
    route = respx.post(endpoint).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": " Réponse OK "}}]},
    ))

    result = await ask_llm("Salut", provider, "custom-model", "Sois bref.", "override-key", 12)

    assert result == "Réponse OK"
    request = route.calls[0].request
    assert request.headers["Authorization"] == "Bearer override-key"
    assert request.extensions["timeout"]["read"] == 12
    assert json.loads(request.content) == {
        "model": "custom-model",
        "messages": [
            {"role": "system", "content": "Sois bref."},
            {"role": "user", "content": "Salut"},
        ],
    }


@pytest.mark.asyncio
@respx.mock
async def test_openrouter_success_keeps_existing_defaults_and_headers(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-valid")
    monkeypatch.delenv("OPENROUTER_DEFAULT_MODEL", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)
    route = respx.post(OPENROUTER_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": "Réponse OK"}}]},
    ))

    assert await ask_llm("Salut", provider="openrouter") == "Réponse OK"

    request = route.calls[0].request
    assert request.headers["Authorization"] == "Bearer sk-or-valid"
    assert request.headers["HTTP-Referer"] == "https://ton-app.local"
    assert request.headers["X-Title"] == "Mon Application"
    assert request.extensions["timeout"]["read"] == 45.0
    assert json.loads(request.content) == {
        "model": "openai/gpt-oss-20b",
        "messages": [{"role": "user", "content": "Salut"}],
    }


@pytest.mark.asyncio
@respx.mock
async def test_cloud_timeout_can_be_configured_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_valid")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "23")
    route = respx.post(GROQ_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": "Réponse"}}]},
    ))

    await ask_llm("Salut", provider="groq")

    assert route.calls[0].request.extensions["timeout"]["read"] == 23


@pytest.mark.asyncio
@pytest.mark.parametrize("timeout", ["invalid", "0", "-1", "nan"])
async def test_invalid_cloud_timeout_from_env_is_rejected(monkeypatch, timeout):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_valid")
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", timeout)

    with pytest.raises(LLMProviderError, match="LLM_TIMEOUT_SECONDS"):
        await ask_llm("Salut", provider="groq")


@pytest.fixture
def ollama_env(monkeypatch):
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_SECONDS", raising=False)


@pytest.mark.asyncio
@respx.mock
async def test_ollama_without_api_key(ollama_env, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    route = respx.post(OLLAMA_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": " Paris. ", "reasoning": "Ignoré"}}]},
    ))

    assert await ask_llm("Capitale de la France ?", provider="ollama") == "Paris."

    request = route.calls[0].request
    assert "Authorization" not in request.headers
    assert request.extensions["timeout"]["read"] == 180.0
    assert json.loads(request.content) == {
        "model": "qwen3:1.7b-q4_K_M",
        "messages": [{"role": "user", "content": "Capitale de la France ?"}],
        "stream": False,
        "temperature": 0.7,
        "top_p": 0.9,
        "max_tokens": 256,
        "reasoning_effort": "none",
    }


@pytest.mark.asyncio
@respx.mock
async def test_ollama_url_and_model_from_env(ollama_env, monkeypatch):
    endpoint = "http://ollama:11434/v1/chat/completions"
    monkeypatch.setenv("OLLAMA_BASE_URL", endpoint)
    monkeypatch.setenv("OLLAMA_MODEL", "phi4-mini")
    route = respx.post(endpoint).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": "Bonjour"}}]},
    ))

    assert await ask_llm("Salut", provider="ollama") == "Bonjour"
    assert json.loads(route.calls[0].request.content)["model"] == "phi4-mini"

    await ask_llm("Salut", provider="ollama", model="qwen3:4b-q4_K_M")
    assert json.loads(route.calls[1].request.content)["model"] == "qwen3:4b-q4_K_M"


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("provider, endpoint", [("ollama", OLLAMA_URL), ("groq", GROQ_URL)])
async def test_sampling_overrides(ollama_env, monkeypatch, provider, endpoint):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_valid")
    route = respx.post(endpoint).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": "Réponse"}}]},
    ))

    await ask_llm("Salut", provider=provider, temperature=0, top_p=0.8,
                  max_tokens=64, seed=0, reasoning_effort="low", timeout_seconds=12)

    request = route.calls[0].request
    payload = json.loads(request.content)
    assert payload["temperature"] == 0
    assert payload["top_p"] == 0.8
    assert payload["max_tokens"] == 64
    assert payload["seed"] == 0
    assert payload["reasoning_effort"] == "low"
    assert request.extensions["timeout"]["read"] == 12


@pytest.mark.asyncio
@respx.mock
async def test_ollama_independent_generations(ollama_env):
    route = respx.post(OLLAMA_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": "Réponse"}}]},
    ))
    for seed in range(42, 45):
        await ask_llm("Même question", provider="ollama", system_prompt="Sois bref.", seed=seed)

    assert route.call_count == 3
    for index, call in enumerate(route.calls):
        payload = json.loads(call.request.content)
        assert payload["messages"] == [
            {"role": "system", "content": "Sois bref."},
            {"role": "user", "content": "Même question"},
        ]
        assert payload["seed"] == 42 + index


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("timeout, expected", [(None, 180), (12, 12)])
async def test_ollama_timeout(ollama_env, monkeypatch, timeout, expected):
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "23")
    respx.post(OLLAMA_URL).mock(side_effect=httpx.ReadTimeout("Timeout"))
    with pytest.raises(LLMProviderError, match=f"Délai dépassé après {expected} s \\(Ollama\\)"):
        await ask_llm("Salut", provider="ollama", timeout_seconds=timeout)


@pytest.mark.asyncio
@respx.mock
async def test_ollama_unreachable(ollama_env):
    respx.post(OLLAMA_URL).mock(side_effect=httpx.ConnectError("Connection refused"))
    with pytest.raises(LLMProviderError, match="impossible de joindre Ollama"):
        await ask_llm("Salut", provider="ollama")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("status, message", [(404, "Modèle indisponible"), (503, "problème temporaire")])
async def test_ollama_http_errors(ollama_env, status, message):
    respx.post(OLLAMA_URL).mock(return_value=httpx.Response(status, json={"error": "model not found"}))
    with pytest.raises(LLMProviderError, match=message):
        await ask_llm("Salut", provider="ollama")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("content", [None, "", "  ", []])
async def test_ollama_empty_or_invalid_content(ollama_env, content):
    respx.post(OLLAMA_URL).mock(return_value=httpx.Response(
        200, json={"choices": [{"message": {"content": content}}]},
    ))
    with pytest.raises(LLMProviderError, match="Réponse vide ou invalide"):
        await ask_llm("Salut", provider="ollama")


@pytest.mark.asyncio
@respx.mock
@pytest.mark.parametrize("response", [httpx.Response(200, text="invalid json"), httpx.Response(200, json={})])
async def test_ollama_malformed_response(ollama_env, response):
    respx.post(OLLAMA_URL).mock(return_value=response)
    with pytest.raises(LLMProviderError, match="Format de réponse inattendu"):
        await ask_llm("Salut", provider="ollama")
