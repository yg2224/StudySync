import os
import sys

import pytest


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)


@pytest.fixture
def sample_config():
    from data.config_runtime import get_default_config

    config = get_default_config()
    provider = next(provider for provider in config["providers"] if provider["id"] == "openrouter")
    provider["api_key"] = "sk-or-test"
    config["openrouter_api_key"] = "sk-or-test"
    return config
