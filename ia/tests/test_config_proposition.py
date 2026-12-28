"""Tests de la configuration proposée (ia/propositions/config_proposition.py)."""
import pytest

from config_proposition import ConfigError, Settings, load_settings

SECRET = "sk-SECRET-123"


def settings(**kw):
    base = dict(groq_api_key=SECRET, openrouter_api_key=SECRET)
    base.update(kw)
    return Settings(**base)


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
