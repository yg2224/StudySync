import json

from data import config_runtime
from ui.web import WebUI


def build_client(monkeypatch, tmp_path, sample_config):
    config_path = tmp_path / "nova_config.json"
    config_path.write_text(json.dumps(sample_config), encoding="utf-8")

    class TempConfigManager(config_runtime.ConfigManager):
        def __init__(self, config_file=None):
            super().__init__(str(config_path))

    monkeypatch.setattr(config_runtime, "ConfigManager", TempConfigManager)
    web_ui = WebUI(TempConfigManager().load_config(), port=5678)
    return web_ui.app.test_client(), TempConfigManager(str(config_path))


def test_create_provider_endpoint(monkeypatch, tmp_path, sample_config):
    client, manager = build_client(monkeypatch, tmp_path, sample_config)

    response = client.post(
        "/api/model-providers",
        json={
            "id": "custom-openai",
            "label": "Custom OpenAI",
            "base_url": "https://example.com/v1",
            "api_key": "sk-test",
            "enabled": True,
        },
    )

    assert response.status_code == 200
    config = manager.load_config()
    assert any(provider["id"] == "custom-openai" for provider in config["providers"])


def test_create_model_endpoint(monkeypatch, tmp_path, sample_config):
    sample_config["providers"].append(
        {
            "id": "custom-openai",
            "label": "Custom OpenAI",
            "base_url": "https://example.com/v1",
            "api_key": "sk-test",
            "enabled": True,
            "is_builtin": False,
        }
    )
    client, manager = build_client(monkeypatch, tmp_path, sample_config)

    response = client.post(
        "/api/models",
        json={
            "provider_id": "custom-openai",
            "model_id": "gpt-custom-mini",
            "label": "GPT Custom Mini",
            "supports_vision": False,
            "enabled": True,
        },
    )

    assert response.status_code == 200
    config = manager.load_config()
    assert any(model["key"] == "custom-openai::gpt-custom-mini" for model in config["models"])


def test_delete_in_use_model_is_blocked(monkeypatch, tmp_path, sample_config):
    client, _ = build_client(monkeypatch, tmp_path, sample_config)

    response = client.delete("/api/models/openrouter::openai/gpt-4o-mini")

    assert response.status_code == 400
    assert response.get_json()["error"]


def test_test_model_endpoint_returns_structured_result(monkeypatch, tmp_path, sample_config):
    client, _ = build_client(monkeypatch, tmp_path, sample_config)

    monkeypatch.setattr(
        "core.model_client.test_model_connection",
        lambda *args, **kwargs: {
            "ok": True,
            "provider_id": "openrouter",
            "model_id": "openai/gpt-4o-mini",
            "status_code": 200,
            "latency_ms": 12,
            "raw_preview": "OK",
        },
    )

    response = client.post(
        "/api/models/test",
        json={"provider_id": "openrouter", "model_id": "openai/gpt-4o-mini"},
    )

    assert response.status_code == 200
    assert response.get_json()["ok"] is True
