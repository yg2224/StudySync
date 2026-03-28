from data.config_runtime import build_model_key

from core.model_client import get_provider_for_model as get_provider_for_model_from_registry
from core.model_client import post_chat_completions as post_chat_completions_from_registry


def get_provider_for_model(config_or_model, model=None):
    """兼容旧导入，支持旧签名与新签名。"""
    if model is None:
        return "openrouter"
    return get_provider_for_model_from_registry(config_or_model, model)


def post_chat_completions(config, model, messages, timeout=120):
    """兼容旧导入，自动把裸模型名映射到 OpenRouter 供应商。"""
    selected_value = model if "::" in str(model) else build_model_key("openrouter", model)
    return post_chat_completions_from_registry(config, selected_value, messages, timeout=timeout)
