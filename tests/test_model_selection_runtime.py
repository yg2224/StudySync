from unittest.mock import Mock

from core.key_points import KeyPointsExtractor
from core.letter import LetterGenerator
from core.screenshot import ScreenshotManager
from data.config_runtime import get_default_config


def make_config():
    config = get_default_config()
    provider = next(provider for provider in config["providers"] if provider["id"] == "openrouter")
    provider["api_key"] = "sk-or-test"
    config["openrouter_api_key"] = "sk-or-test"
    return config


def test_letter_generator_accepts_model_key_on_error_path(monkeypatch, capsys):
    generator = LetterGenerator(make_config())
    response = Mock(status_code=500, text="boom", json=lambda: {"error": "boom"})

    monkeypatch.setattr("core.letter.post_chat_completions", lambda *args, **kwargs: response)

    assert generator._call_api_for_letter("openrouter::openai/gpt-4o-mini", "system", "prompt") is None
    assert "via OpenRouter" in capsys.readouterr().out


def test_key_points_accepts_model_key_on_error_path(monkeypatch, tmp_path, capsys):
    config = make_config()
    config["key_points_folder"] = str(tmp_path)
    extractor = KeyPointsExtractor(config, [])
    response = Mock(status_code=500, text="boom")

    monkeypatch.setattr("core.key_points.post_chat_completions", lambda *args, **kwargs: response)

    assert extractor._make_key_points_request("prompt", "openrouter::openai/gpt-4o-mini", "20260328") is None
    assert "via OpenRouter" in capsys.readouterr().out


def test_screenshot_manager_accepts_model_key_on_error_path(monkeypatch, tmp_path, capsys):
    config = make_config()
    config["screenshots_folder"] = str(tmp_path)
    manager = ScreenshotManager(config)
    response = Mock(status_code=500, json=lambda: {"error": "boom"})

    monkeypatch.setattr(manager, "image_to_base64", lambda *args, **kwargs: ("encoded", "image/png"))
    monkeypatch.setattr("core.screenshot.post_chat_completions", lambda *args, **kwargs: response)

    assert manager.extract_text_from_image("fake.png") == ""
    assert "via OpenRouter" in capsys.readouterr().out
