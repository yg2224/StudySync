import json

from data.config_runtime import ConfigManager, build_model_key, get_default_config


def test_default_config_contains_provider_and_model_registry():
    config = get_default_config()

    assert config["providers"]
    assert config["models"]
    assert config["providers"][0]["id"] == "openrouter"
    assert config["screenshot_model"] == build_model_key("openrouter", "openai/gpt-4o-mini")


def test_load_config_migrates_legacy_model_fields(tmp_path):
    config_path = tmp_path / "nova_config.json"
    config_path.write_text(
        json.dumps(
            {
                "openrouter_api_key": "sk-or-test",
                "custom_models": ["openai/gpt-4.1-mini"],
                "screenshot_model": "openai/gpt-4o-mini",
                "keypoints_model": "openai/gpt-4.1-mini",
                "letter_model": "openai/gpt-4o-mini",
            }
        ),
        encoding="utf-8",
    )

    manager = ConfigManager(str(config_path))
    config = manager.load_config()

    assert any(provider["id"] == "openrouter" for provider in config["providers"])
    assert any(model["model_id"] == "openai/gpt-4.1-mini" for model in config["models"])
    assert config["screenshot_model"] == build_model_key("openrouter", "openai/gpt-4o-mini")
    assert config["keypoints_model"] == build_model_key("openrouter", "openai/gpt-4.1-mini")
