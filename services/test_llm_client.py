import httpx
import pytest
import respx
from llm_client import LLMProviderError, ask_llm

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


@pytest.mark.asyncio
@respx.mock
async def test_ask_llm_loads_key_from_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_from_env")
    route = respx.post(GROQ_URL).mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "Réponse OK"}}]},
        )
    )

    result = await ask_llm("Salut", provider="groq")

    assert result == "Réponse OK"
    assert route.calls[0].request.headers["Authorization"] == "Bearer gsk_from_env"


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
    respx.post(GROQ_URL).mock(side_effect=httpx.ReadTimeout("Timeout"))

    with pytest.raises(LLMProviderError, match="Délai dépassé après 45 s"):
        await ask_llm("Salut", provider="groq")
