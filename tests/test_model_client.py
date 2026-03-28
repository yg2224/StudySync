from unittest.mock import Mock

from core import model_client
from data.config_runtime import get_default_config


def make_config():
    config = get_default_config()
    provider = next(provider for provider in config["providers"] if provider["id"] == "openrouter")
    provider["api_key"] = "sk-or-test"
    config["openrouter_api_key"] = "sk-or-test"
    return config


def test_get_provider_for_model_uses_registry():
    config = make_config()

    provider = model_client.get_provider_for_model(config, "openrouter::openai/gpt-4o-mini")

    assert provider["id"] == "openrouter"
    assert provider["base_url"] == "https://openrouter.ai/api/v1"


def test_post_chat_completions_uses_resolved_model_id(monkeypatch):
    config = make_config()
    captured = {}

    def fake_post(url, headers, payload, timeout):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = payload
        captured["timeout"] = timeout
        return Mock(status_code=200, json=lambda: {"choices": [{"message": {"content": "OK"}}]})

    monkeypatch.setattr(model_client, "_post_with_proxy_fallback", fake_post)

    response = model_client.post_chat_completions(
        config,
        "openrouter::openai/gpt-4o-mini",
        [{"role": "user", "content": "hello"}],
        timeout=12,
    )

    assert response.status_code == 200
    assert captured["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert captured["payload"]["model"] == "openai/gpt-4o-mini"
    assert captured["timeout"] == 12


def test_test_model_connection_returns_structured_success(monkeypatch):
    config = make_config()
    response = Mock(
        status_code=200,
        json=lambda: {"choices": [{"message": {"content": "OK"}}]},
        text='{"choices":[{"message":{"content":"OK"}}]}',
    )

    monkeypatch.setattr(model_client, "post_chat_completions", lambda *args, **kwargs: response)

    result = model_client.test_model_connection(config, "openrouter", "openai/gpt-4o-mini")

    assert result["ok"] is True
    assert result["status_code"] == 200
    assert result["raw_preview"] == "OK"
    assert result["provider_id"] == "openrouter"


def test_test_model_connection_reports_config_error_when_api_key_missing():
    config = get_default_config()

    result = model_client.test_model_connection(config, "openrouter", "openai/gpt-4o-mini")

    assert result["ok"] is False
    assert result["error_type"] == "config_error"
