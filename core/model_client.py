import os
import time
from urllib.parse import urlparse

import requests

from data.config_runtime import build_model_key, find_model, find_provider, migrate_model_selection


MODEL_TEST_MESSAGE = [{"role": "user", "content": "Reply with OK only."}]


def resolve_model_selection(config, selected_value):
    """把选择值解析成模型与供应商。"""
    model_key = migrate_model_selection(selected_value)
    model = find_model(config, model_key)
    if not model:
        raise ValueError(f"Model not found: {selected_value}")

    provider = find_provider(config, model.get("provider_id"))
    if not provider:
        raise ValueError(f"Provider not found for model: {selected_value}")
    if not provider.get("enabled", True):
        raise ValueError(f"Provider is disabled: {provider.get('id')}")

    base_url = (provider.get("base_url") or "").strip().rstrip("/")
    api_key = (provider.get("api_key") or "").strip()

    if not base_url:
        raise ValueError(f"Provider base_url is empty: {provider.get('id')}")
    if not api_key:
        raise ValueError(f"Provider API key not configured: {provider.get('id')}")

    return model_key, model, provider, base_url, api_key


def get_provider_for_model(config, selected_value):
    """根据模型选择返回供应商对象。"""
    _, _, provider, _, _ = resolve_model_selection(config, selected_value)
    return provider


def post_chat_completions(config, selected_value, messages, timeout=120):
    """发送聊天补全请求到模型所属供应商。"""
    _, model, provider, base_url, api_key = resolve_model_selection(config, selected_value)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model["model_id"],
        "messages": messages,
    }
    return _post_with_proxy_fallback(
        url=f"{base_url}/chat/completions",
        headers=headers,
        payload=payload,
        timeout=timeout,
    )


def test_model_connection(config, provider_id, model_id, base_url=None, api_key=None, timeout=30):
    """测试模型文本连通性，并返回结构化结果。"""
    started_at = time.perf_counter()
    model_key = build_model_key(provider_id, model_id)
    provider = find_provider(config, provider_id)

    if not provider:
        return _build_test_error(provider_id, model_id, started_at, "config_error", "Provider not found")

    effective_provider = _build_effective_provider(provider, base_url=base_url, api_key=api_key)
    missing_field = _get_missing_provider_field(effective_provider)
    if missing_field:
        return _build_test_error(
            provider_id,
            model_id,
            started_at,
            "config_error",
            f"{missing_field} not configured",
        )

    runtime_config = _build_runtime_test_config(config, provider_id, effective_provider)

    try:
        response = post_chat_completions(
            runtime_config,
            model_key,
            MODEL_TEST_MESSAGE,
            timeout=timeout,
        )
        latency_ms = int((time.perf_counter() - started_at) * 1000)
        payload = response.json()
        if response.status_code != 200:
            return _build_http_error_result(provider_id, model_id, latency_ms, response)

        content = _extract_content(payload)
        if not content:
            return _build_test_result(
                ok=False,
                provider_id=provider_id,
                model_id=model_id,
                latency_ms=latency_ms,
                status_code=response.status_code,
                error_type="bad_response",
                message="Empty response content",
            )

        return _build_test_result(
            ok=True,
            provider_id=provider_id,
            model_id=model_id,
            latency_ms=latency_ms,
            status_code=response.status_code,
            message=content,
            raw_preview=content[:200],
        )
    except requests.exceptions.Timeout:
        return _build_test_error(provider_id, model_id, started_at, "timeout", "Request timed out")
    except requests.exceptions.RequestException as exc:
        return _build_test_error(provider_id, model_id, started_at, "network_error", str(exc))
    except ValueError as exc:
        return _build_test_error(provider_id, model_id, started_at, "config_error", str(exc))
    except Exception as exc:
        return _build_test_error(provider_id, model_id, started_at, "bad_response", str(exc))


def _extract_content(payload):
    """提取聊天补全文本。"""
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content", "")
    if isinstance(content, list):
        parts = [item.get("text", "") for item in content if isinstance(item, dict)]
        return "".join(parts).strip()
    return str(content).strip()


def _classify_http_error(status_code):
    """按状态码归类错误。"""
    if status_code in (401, 403):
        return "auth_error"
    if status_code == 404:
        return "not_found"
    return "http_error"


def _build_effective_provider(provider, base_url=None, api_key=None):
    """Build a provider object with optional runtime overrides."""
    effective_provider = dict(provider)
    if base_url is not None:
        effective_provider["base_url"] = base_url
    if api_key is not None:
        effective_provider["api_key"] = api_key
    return effective_provider


def _build_runtime_test_config(config, provider_id, effective_provider):
    """Clone config with the runtime provider override applied."""
    runtime_config = dict(config)
    runtime_config["providers"] = [
        effective_provider if item.get("id") == provider_id else item for item in config.get("providers", [])
    ]
    return runtime_config


def _get_missing_provider_field(provider):
    """Return the first required provider field that is missing."""
    required_fields = (
        ("api_key", "API key"),
        ("base_url", "Base URL"),
    )
    for field_name, label in required_fields:
        if not (provider.get(field_name) or "").strip():
            return label
    return None


def _build_http_error_result(provider_id, model_id, latency_ms, response):
    """Build a structured HTTP error result."""
    return _build_test_result(
        ok=False,
        provider_id=provider_id,
        model_id=model_id,
        latency_ms=latency_ms,
        status_code=response.status_code,
        error_type=_classify_http_error(response.status_code),
        message=response.text[:300],
    )


def _build_test_error(provider_id, model_id, started_at, error_type, message):
    """Build a structured error result using the current timer."""
    return _build_test_result(
        ok=False,
        provider_id=provider_id,
        model_id=model_id,
        latency_ms=int((time.perf_counter() - started_at) * 1000),
        error_type=error_type,
        message=message,
    )


def _build_test_result(ok, provider_id, model_id, latency_ms, status_code=None, error_type=None, message="", raw_preview=None):
    """统一生成测试结果。"""
    result = {
        "ok": ok,
        "provider_id": provider_id,
        "model_id": model_id,
        "latency_ms": latency_ms,
        "message": message,
    }
    if status_code is not None:
        result["status_code"] = status_code
    if not ok:
        result["error_type"] = error_type or "http_error"
    if raw_preview is not None:
        result["raw_preview"] = raw_preview
    return result


def _clean_proxy_value(value):
    """清理代理值中的异常引号与空白。"""
    if not value:
        return ""
    cleaned = str(value).strip().strip('"').strip("'").strip("“”").strip("‘’").strip()
    return cleaned


def _is_valid_proxy_url(url):
    """验证代理 URL 基本格式。"""
    if not url:
        return False
    try:
        parsed = urlparse(url)
        return bool(parsed.scheme and parsed.netloc)
    except Exception:
        return False


def _get_sanitized_proxies():
    """从环境变量提取并清理代理配置。"""
    proxy_candidates = [
        os.environ.get("HTTPS_PROXY"),
        os.environ.get("https_proxy"),
        os.environ.get("HTTP_PROXY"),
        os.environ.get("http_proxy")
    ]

    cleaned = [p for p in (_clean_proxy_value(v) for v in proxy_candidates) if _is_valid_proxy_url(p)]
    if not cleaned:
        return {}

    # requests 支持分别配置 http/https，优先使用第一个可用值
    proxy_url = cleaned[0]
    return {
        "http": proxy_url,
        "https": proxy_url
    }


def _create_session(proxies=None):
    """创建 requests 会话，禁用脏环境变量自动注入。"""
    session = requests.Session()
    session.trust_env = False
    if proxies:
        session.proxies.update(proxies)
    return session


def _post_with_proxy_fallback(url, headers, payload, timeout):
    """
    请求策略：
    1) 若环境存在可用代理，先走清理后的代理；
    2) 代理失败后自动直连重试一次。
    """
    proxies = _get_sanitized_proxies()
    attempts = []
    if proxies:
        attempts.append(proxies)
    attempts.append(None)  # direct

    last_error = None
    for proxy_cfg in attempts:
        session = _create_session(proxy_cfg)
        try:
            return session.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.exceptions.RequestException as e:
            last_error = e
            continue

    if last_error:
        raise last_error
    raise RuntimeError("Unknown network error when calling chat completions")
