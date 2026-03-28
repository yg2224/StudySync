import copy
import json
import os
import socket


OPENROUTER_PROVIDER_ID = "openrouter"
OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"
DEFAULT_MODEL_ID = "openai/gpt-4o-mini"

BUILTIN_MODEL_SPECS = [
    {"model_id": "openai/gpt-4o-mini", "label": "GPT-4o Mini", "supports_vision": True},
    {"model_id": "openai/gpt-4o", "label": "GPT-4o", "supports_vision": True},
    {"model_id": "openai/o3-mini", "label": "OpenAI O3 Mini", "supports_vision": False},
    {"model_id": "anthropic/claude-3-7-sonnet", "label": "Claude 3.7 Sonnet", "supports_vision": True},
    {"model_id": "google/gemini-2.0-flash-001", "label": "Gemini 2.0 Flash", "supports_vision": True},
    {"model_id": "google/gemma-3-27b-it", "label": "Gemma 3 (27B)", "supports_vision": False},
    {"model_id": "google/gemma-3-27b-it:free", "label": "Gemma 3 (Free)", "supports_vision": False},
]


def is_modelscope_model(model):
    """兼容旧调用：当前运行时统一走可配置供应商注册表。"""
    return False


def build_model_key(provider_id, model_id):
    """构建模型唯一键。"""
    return f"{provider_id}::{model_id}"


def split_model_key(model_key):
    """拆分模型 key。"""
    if not isinstance(model_key, str) or "::" not in model_key:
        return None, None
    provider_id, model_id = model_key.split("::", 1)
    return provider_id.strip(), model_id.strip()


def get_builtin_providers():
    """返回内置供应商列表。"""
    return [
        {
            "id": OPENROUTER_PROVIDER_ID,
            "label": "OpenRouter",
            "base_url": OPENROUTER_API_BASE,
            "api_key": "",
            "enabled": True,
            "is_builtin": True,
        }
    ]


def get_builtin_models():
    """返回内置模型列表。"""
    models = []
    for spec in BUILTIN_MODEL_SPECS:
        models.append(
            {
                "key": build_model_key(OPENROUTER_PROVIDER_ID, spec["model_id"]),
                "provider_id": OPENROUTER_PROVIDER_ID,
                "model_id": spec["model_id"],
                "label": spec["label"],
                "supports_vision": spec["supports_vision"],
                "enabled": True,
                "is_builtin": True,
            }
        )
    return models


def get_app_data_dir():
    """获取可写配置目录，优先 APPDATA，失败回退项目内。"""

    def is_writable_dir(path):
        try:
            os.makedirs(path, exist_ok=True)
            test_file = os.path.join(path, ".write_test.tmp")
            with open(test_file, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test_file)
            return True
        except Exception:
            return False

    app_data = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NovaProject")
    if is_writable_dir(app_data):
        return app_data

    project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    fallback_dir = os.path.join(project_root, ".nova_runtime")
    os.makedirs(fallback_dir, exist_ok=True)
    return fallback_dir


def ensure_model_registry(config):
    """补齐配置中的供应商和模型注册表。"""
    existing_providers = {provider["id"]: provider for provider in config.get("providers", []) if provider.get("id")}
    for provider in get_builtin_providers():
        merged = copy.deepcopy(provider)
        merged.update(existing_providers.get(provider["id"], {}))
        merged["base_url"] = (merged.get("base_url") or "").strip().rstrip("/")
        existing_providers[provider["id"]] = merged

    existing_models = {model["key"]: model for model in config.get("models", []) if model.get("key")}
    for model in get_builtin_models():
        merged = copy.deepcopy(model)
        merged.update(existing_models.get(model["key"], {}))
        existing_models[model["key"]] = merged

    for model_id in config.get("custom_models") or []:
        if not isinstance(model_id, str) or not model_id.strip():
            continue
        clean_model_id = model_id.strip()
        model_key = build_model_key(OPENROUTER_PROVIDER_ID, clean_model_id)
        existing_models.setdefault(
            model_key,
            {
                "key": model_key,
                "provider_id": OPENROUTER_PROVIDER_ID,
                "model_id": clean_model_id,
                "label": clean_model_id,
                "supports_vision": False,
                "enabled": True,
                "is_builtin": False,
            },
        )

    config["providers"] = list(existing_providers.values())
    config["models"] = list(existing_models.values())
    return config


def migrate_model_selection(value):
    """把旧的裸模型名升级为模型 key。"""
    if not value:
        return value
    provider_id, model_id = split_model_key(value)
    if provider_id and model_id:
        return value
    return build_model_key(OPENROUTER_PROVIDER_ID, str(value).strip())


def find_provider(config, provider_id):
    """按 id 查找供应商。"""
    for provider in config.get("providers", []):
        if provider.get("id") == provider_id:
            return provider
    return None


def find_model(config, model_key):
    """按模型 key 查找模型。"""
    for model in config.get("models", []):
        if model.get("key") == model_key:
            return model
    return None


def get_default_config():
    """获取默认配置。"""
    app_data = get_app_data_dir()
    nova_data_dir = os.path.join(app_data, "NovaData")
    screenshots_dir = os.path.join(nova_data_dir, "screenshots")
    key_points_dir = os.path.join(nova_data_dir, "key_points")

    return {
        "username": os.environ.get("USERNAME", socket.gethostname()),
        "auto_sync": True,
        "auto_launch": False,
        "morning_webui_launch": True,
        "morning_cutoff_hour": 11,
        "shared_folder": "",
        "local_folder": nova_data_dir,
        "screenshots_folder": screenshots_dir,
        "key_points_folder": key_points_dir,
        "letter_style": "",
        "letter_language": "English",
        "app_icon": "lightbulb",
        "screenshot_interval": 180,
        "keypoints_threshold": 15,
        "letter_generation_time": "21:00",
        "screenshot_retention_days": 7,
        "sync_frequency_minutes": 15,
        "providers": get_builtin_providers(),
        "models": get_builtin_models(),
        "screenshot_model": build_model_key(OPENROUTER_PROVIDER_ID, DEFAULT_MODEL_ID),
        "keypoints_model": build_model_key(OPENROUTER_PROVIDER_ID, DEFAULT_MODEL_ID),
        "letter_model": build_model_key(OPENROUTER_PROVIDER_ID, DEFAULT_MODEL_ID),
        "alternative_models": {"screenshot": [], "keypoints": [], "letter": []},
        "custom_models": [],
        "openrouter_api_key": "",
        "openrouter_api_base": OPENROUTER_API_BASE,
    }


def migrate_config(config):
    """把旧配置迁移到新的供应商与模型结构。"""
    migrated = get_default_config()
    migrated.update(config or {})
    migrated = ensure_model_registry(migrated)

    migrated["screenshot_model"] = migrate_model_selection(migrated.get("screenshot_model"))
    migrated["keypoints_model"] = migrate_model_selection(migrated.get("keypoints_model"))
    migrated["letter_model"] = migrate_model_selection(migrated.get("letter_model"))

    alternative_models = migrated.get("alternative_models") or {}
    migrated["alternative_models"] = {
        "screenshot": [migrate_model_selection(value) for value in alternative_models.get("screenshot", []) if value],
        "keypoints": [migrate_model_selection(value) for value in alternative_models.get("keypoints", []) if value],
        "letter": [migrate_model_selection(value) for value in alternative_models.get("letter", []) if value],
    }

    provider = find_provider(migrated, OPENROUTER_PROVIDER_ID)
    if provider:
        provider["api_key"] = (migrated.get("openrouter_api_key") or provider.get("api_key") or "").strip()
        provider["base_url"] = (migrated.get("openrouter_api_base") or provider.get("base_url") or OPENROUTER_API_BASE).strip().rstrip("/")
        migrated["openrouter_api_key"] = provider["api_key"]
        migrated["openrouter_api_base"] = provider["base_url"]

    return migrated


def init_config():
    """初始化配置文件。"""
    app_data = get_app_data_dir()
    config_path = os.path.join(app_data, "nova_config.json")
    default_config = get_default_config()

    for path in (
        default_config["local_folder"],
        default_config["screenshots_folder"],
        default_config["key_points_folder"],
        os.path.join(default_config["local_folder"], "nova_letters"),
    ):
        os.makedirs(path, exist_ok=True)

    if not os.path.exists(config_path):
        migrated = False
        legacy_app_data = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "NovaProject")
        legacy_config_path = os.path.join(legacy_app_data, "nova_config.json")
        if legacy_config_path != config_path and os.path.exists(legacy_config_path):
            try:
                with open(legacy_config_path, "r", encoding="utf-8") as f:
                    legacy_config = json.load(f)
                with open(config_path, "w", encoding="utf-8") as f:
                    json.dump(migrate_config(legacy_config), f, indent=4)
                migrated = True
            except Exception:
                migrated = False
        if not migrated:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(default_config, f, indent=4)

    return config_path


class ConfigManager:
    """管理应用配置。"""

    def __init__(self, config_file=None):
        self.config_file = config_file or init_config()

    def load_config(self):
        """读取配置，并自动迁移到新结构。"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    raw_config = json.load(f)
                migrated = migrate_config(raw_config)
                if migrated != raw_config:
                    self.save_config(migrated)
                return migrated
            except Exception:
                return get_default_config()
        return get_default_config()

    def save_config(self, config):
        """保存配置。"""
        try:
            normalized = migrate_config(config)
            tmp_path = f"{self.config_file}.tmp"
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(normalized, f, indent=4)
                try:
                    os.replace(tmp_path, self.config_file)
                except PermissionError:
                    with open(self.config_file, "w", encoding="utf-8") as f:
                        json.dump(normalized, f, indent=4)
                    if os.path.exists(tmp_path):
                        os.remove(tmp_path)
            except PermissionError:
                with open(self.config_file, "w", encoding="utf-8") as f:
                    json.dump(normalized, f, indent=4)
            return True
        except Exception as e:
            print(f"Error saving config: {e}")
            return False

    def update_config(self, key, value):
        """更新单个配置项。"""
        config = self.load_config()
        config[key] = value
        return self.save_config(config)

    def update_multiple(self, updates):
        """更新多个配置项。"""
        config = self.load_config()
        for key, value in updates.items():
            config[key] = value
            if key == "local_folder" and value:
                try:
                    os.makedirs(value, exist_ok=True)
                    config["screenshots_folder"] = os.path.join(value, "screenshots")
                    config["key_points_folder"] = os.path.join(value, "key_points")
                    os.makedirs(config["screenshots_folder"], exist_ok=True)
                    os.makedirs(config["key_points_folder"], exist_ok=True)
                except Exception as e:
                    print(f"Error updating folder paths: {e}")
        return self.save_config(config)

    def get(self, key, default=None):
        """获取配置值。"""
        config = self.load_config()
        return config.get(key, default)

    def validate_api_key(self):
        """验证当前用途模型是否都有可用密钥。"""
        config = self.load_config()
        for selection_key in (
            config.get("screenshot_model"),
            config.get("keypoints_model"),
            config.get("letter_model"),
        ):
            if not selection_key:
                continue
            model = find_model(config, selection_key)
            if not model:
                return False
            provider = find_provider(config, model.get("provider_id"))
            if not provider or not (provider.get("api_key") or "").strip():
                return False
        return True

    def validate_folders(self):
        """验证目录是否存在且可写。"""
        folders = {
            "local_folder": self.get("local_folder"),
            "screenshots_folder": self.get("screenshots_folder"),
            "key_points_folder": self.get("key_points_folder"),
        }
        results = {}
        for name, folder in folders.items():
            if not folder:
                results[name] = False
                continue
            try:
                os.makedirs(folder, exist_ok=True)
                results[name] = os.path.exists(folder) and os.access(folder, os.W_OK)
            except Exception:
                results[name] = False

        shared_folder = self.get("shared_folder")
        if shared_folder:
            results["shared_folder"] = os.path.exists(shared_folder) and os.access(shared_folder, os.W_OK)
        else:
            results["shared_folder"] = None
        return results
