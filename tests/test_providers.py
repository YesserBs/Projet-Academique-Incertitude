"""Tests de la couche commune (étape 2) : aucun appel réel, aucun quota consommé."""
import pytest

from backend.config import ConfigError, Settings, load_settings
from backend.providers import build_registry, call_llm
from backend.providers import common as c
from backend.providers.groq_client import GroqProvider
from backend.providers.openrouter_client import (OpenRouterProvider, fetch_catalog,
                                                 filter_catalog, normalize_catalog)

SECRET = "sk-SECRET-123"
MSG = [{"role": "user", "content": "Capitale de la France ?"}]
PROVIDERS = [GroqProvider, OpenRouterProvider]


def ok_body(text="Paris", model="m-x"):
    return {"model": model, "choices": [{"message": {"content": text}}]}


def settings(**kw):
    base = dict(groq_api_key=SECRET, openrouter_api_key=SECRET)
    base.update(kw)
    return Settings(**base)


# ---------- format commun : même comportement pour les deux fournisseurs ----------
@pytest.mark.parametrize("cls", PROVIDERS)
def test_success_common_format(server, cls):
    server.set(200, ok_body("  Paris  ", "m-real"))
    r = cls(SECRET, server.url).complete("m", MSG, 5)
    d = r.to_dict()
    assert set(d) == {"provider", "model", "status", "answer", "error", "duration_s"}
    assert (d["provider"], d["model"], d["status"], d["answer"], d["error"]) == (
        cls.name, "m-real", "success", "Paris", None)
    assert r.ok and d["duration_s"] >= 0


@pytest.mark.parametrize("cls", PROVIDERS)
def test_request_sent(server, cls):
    server.set(200, ok_body())
    cls(SECRET, server.url).complete("mon/modele:free", MSG, 5, {"max_tokens": 50})
    last = server.last
    assert last["method"] == "POST"
    assert last["headers"]["authorization"] == f"Bearer {SECRET}"
    assert last["body"] == {"model": "mon/modele:free", "messages": MSG, "max_tokens": 50}


def test_openrouter_specific_header_only(server):
    server.set(200, ok_body())
    OpenRouterProvider(SECRET, server.url).complete("m", MSG, 5)
    assert server.last["headers"]["x-title"] == "Incertitude LLM"
    GroqProvider(SECRET, server.url).complete("m", MSG, 5)
    assert "x-title" not in server.last["headers"]


@pytest.mark.parametrize("cls", PROVIDERS)
def test_missing_key_makes_no_request(server, cls):
    r = cls(None, server.url).complete("m", MSG, 5)
    assert r.status == "error" and r.error["code"] == c.MISSING_KEY
    assert server.last is None


@pytest.mark.parametrize("status,code", [
    (401, c.AUTH), (402, c.INSUFFICIENT_CREDITS), (403, c.AUTH), (404, c.MODEL_NOT_FOUND),
    (429, c.RATE_LIMIT), (400, c.BAD_REQUEST), (500, c.PROVIDER_ERROR), (503, c.PROVIDER_ERROR),
])
@pytest.mark.parametrize("cls", PROVIDERS)
def test_http_errors_normalized(server, cls, status, code):
    server.set(status, {"error": {"message": "boom"}})
    r = cls(SECRET, server.url).complete("m", MSG, 5)
    assert r.status == "error" and r.answer is None and r.error["code"] == code


@pytest.mark.parametrize("cls", PROVIDERS)
def test_key_never_leaks(server, cls):
    server.set(401, {"error": {"message": f"bad key {SECRET}"}})
    r = cls(SECRET, server.url).complete("m", MSG, 5)
    assert SECRET not in str(r.to_dict())


@pytest.mark.parametrize("cls", PROVIDERS)
def test_timeout(server, cls):
    server.set(200, ok_body(), sleep=1.0)
    r = cls(SECRET, server.url).complete("m", MSG, 0.2)
    assert r.error["code"] == c.TIMEOUT


@pytest.mark.parametrize("cls", PROVIDERS)
def test_network_error(cls):
    r = cls(SECRET, "http://127.0.0.1:1/x").complete("m", MSG, 2)
    assert r.error["code"] == c.NETWORK


@pytest.mark.parametrize("body", ["pas du json", [1, 2], {"choices": []}, {"x": 1},
                                  {"choices": [{"message": {"content": "  "}}]},
                                  {"choices": [{"message": {"content": None}}]}])
@pytest.mark.parametrize("cls", PROVIDERS)
def test_malformed_response(server, cls, body):
    server.set(200, body)
    r = cls(SECRET, server.url).complete("m", MSG, 5)
    assert r.error["code"] == c.BAD_RESPONSE


def test_openrouter_error_inside_http_200(server):
    server.set(200, {"error": {"code": 429, "message": "upstream limit"}})
    r = OpenRouterProvider(SECRET, server.url).complete("m", MSG, 5)
    assert r.error["code"] == c.RATE_LIMIT


# ---------- validation des entrées : aucune requête réseau ----------
@pytest.mark.parametrize("messages", [None, [], "texte", [{"role": "user"}],
                                      [{"role": "user", "content": "  "}],
                                      [{"role": "hacker", "content": "x"}], ["x"]])
def test_invalid_messages(server, messages):
    r = GroqProvider(SECRET, server.url).complete("m", messages, 5)
    assert r.error["code"] == c.BAD_REQUEST and server.last is None


@pytest.mark.parametrize("options", ["x", {"temperature": 0.9}, {"max_tokens": 0},
                                     {"max_tokens": "10"}, {"max_tokens": True},
                                     {"max_tokens": 10**9}])
def test_invalid_options(server, options):
    r = GroqProvider(SECRET, server.url).complete("m", MSG, 5, options)
    assert r.error["code"] == c.BAD_REQUEST and server.last is None


@pytest.mark.parametrize("timeout", [0, -1, "5", None, True])
def test_invalid_timeout(server, timeout):
    r = GroqProvider(SECRET, server.url).complete("m", MSG, timeout)
    assert r.error["code"] == c.BAD_REQUEST and server.last is None


@pytest.mark.parametrize("model", ["", "   ", None, 42])
def test_invalid_model_in_adapter(server, model):
    r = GroqProvider(SECRET, server.url).complete(model, MSG, 5)
    assert r.error["code"] == c.BAD_REQUEST and server.last is None


# ---------- sélection du fournisseur ----------
def registry(server):
    return build_registry(settings(), {"groq": server.url, "openrouter": server.url})


@pytest.mark.parametrize("name", ["groq", "openrouter"])
def test_select_provider_and_call(server, name):
    server.set(200, ok_body("Paris"))
    r = call_llm(registry(server), name, "mon/modele", MSG, 5)
    assert r.ok and r.provider == name


@pytest.mark.parametrize("provider", ["openai", "", None, 3, "GROQ"])
def test_unknown_provider(server, provider):
    r = call_llm(registry(server), provider, "m", MSG, 5)
    assert r.error["code"] == c.UNKNOWN_PROVIDER and server.last is None


@pytest.mark.parametrize("model", ["", " m", "m x", "m;rm", "../x", "é", "a" * 200, None, 7])
def test_bad_model_id_rejected_before_call(server, model):
    r = call_llm(registry(server), "groq", model, MSG, 5)
    assert r.error["code"] == c.BAD_REQUEST and server.last is None


def test_model_whitelist(server):
    server.set(200, ok_body())
    allowed = {"groq": ["ok/model"]}
    bad = call_llm(registry(server), "groq", "autre/model", MSG, 5, allowed_models=allowed)
    assert bad.error["code"] == c.MODEL_NOT_ALLOWED and server.last is None
    good = call_llm(registry(server), "groq", "ok/model", MSG, 5, allowed_models=allowed)
    assert good.ok
    # fournisseur absent de la liste blanche : tout identifiant valide accepté
    assert call_llm(registry(server), "openrouter", "x/y", MSG, 5, allowed_models=allowed).ok


def test_unconfigured_provider_reports_missing_key(server):
    reg = build_registry(Settings(), {"groq": server.url, "openrouter": server.url})
    assert not reg["groq"].configured
    r = call_llm(reg, "groq", "m", MSG, 5)
    assert r.error["code"] == c.MISSING_KEY and server.last is None


# ---------- catalogue OpenRouter ----------
RAW = {"data": [
    {"id": "openai/gpt-oss-20b", "name": "GPT OSS 20B", "context_length": 131072,
     "pricing": {"prompt": "0.0000001", "completion": "0.0000002"}},
    {"id": "meta-llama/llama-3.3-70b-instruct:free", "name": "Llama 3.3 70B",
     "pricing": {"prompt": "0", "completion": "0"}},
    {"id": "mistralai/mistral-7b", "pricing": {"prompt": "0", "completion": "0"}},
    {"name": "sans id"}, "n'importe quoi", {"id": ""},
]}


def test_normalize_catalog():
    ms = normalize_catalog(RAW)
    assert [m["id"] for m in ms] == ["openai/gpt-oss-20b",
                                     "meta-llama/llama-3.3-70b-instruct:free", "mistralai/mistral-7b"]
    assert ms[0]["provider"] == "openai" and ms[0]["context_length"] == 131072
    assert [m["is_free"] for m in ms] == [False, True, True]
    assert ms[2]["name"] == "mistralai/mistral-7b" and ms[2]["context_length"] is None


@pytest.mark.parametrize("raw", [None, [], {"data": "x"}, {"x": 1}])
def test_normalize_catalog_malformed(raw):
    with pytest.raises(c.ProviderError) as e:
        normalize_catalog(raw)
    assert e.value.code == c.BAD_RESPONSE


def test_filter_catalog():
    ms = normalize_catalog(RAW)
    assert [m["id"] for m in filter_catalog(ms, "LLAMA")] == ["meta-llama/llama-3.3-70b-instruct:free"]
    assert [m["id"] for m in filter_catalog(ms, "openai")] == ["openai/gpt-oss-20b"]
    assert len(filter_catalog(ms, "")) == 3
    assert len(filter_catalog(ms, free_only=True)) == 2
    assert filter_catalog(ms, "inexistant") == []


def test_fetch_catalog(server):
    server.set(200, RAW)
    ms = fetch_catalog(5, server.base + "/api/v1/models")
    assert len(ms) == 3 and server.last["method"] == "GET"
    assert "authorization" not in server.last["headers"]


def test_fetch_catalog_errors(server):
    server.set(503, {"error": {"message": "down"}})
    with pytest.raises(c.ProviderError) as e:
        fetch_catalog(5, server.base + "/m")
    assert e.value.code == c.PROVIDER_ERROR


# ---------- configuration ----------
def test_config_defaults():
    s = load_settings({})
    assert (s.port, s.timeout, s.groq_api_key) == (8765, 45.0, None)
    assert s.groq_model == "openai/gpt-oss-20b"


def test_config_values_and_blank_keys():
    s = load_settings({"GROQ_API_KEY": "  ", "OPENROUTER_API_KEY": "k", "PORT": "9000",
                       "LLM_TIMEOUT_SECONDS": "12.5", "GROQ_MODEL": "a/b"})
    assert s.groq_api_key is None and s.openrouter_api_key == "k"
    assert (s.port, s.timeout, s.groq_model) == (9000, 12.5, "a/b")


@pytest.mark.parametrize("env", [{"PORT": "abc"}, {"PORT": "0"}, {"PORT": "70000"},
                                 {"LLM_TIMEOUT_SECONDS": "x"}, {"LLM_TIMEOUT_SECONDS": "0"},
                                 {"LLM_TIMEOUT_SECONDS": "-3"}])
def test_config_invalid(env):
    with pytest.raises(ConfigError):
        load_settings(env)


def test_public_config_has_no_secret():
    s = settings(groq_api_key=SECRET, openrouter_api_key=None)
    pub = s.public_dict()
    assert SECRET not in str(pub) and SECRET not in repr(s)
    assert pub["providers"]["groq"]["configured"] is True
    assert pub["providers"]["openrouter"]["configured"] is False
