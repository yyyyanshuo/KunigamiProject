from core.runtime import DATA_ROOT, LOCAL_TEST
import os
import json
import random
import re
import time
import requests
import traceback
from datetime import datetime
from core import public_https
from core.log_redaction import redact_sensitive

from core.config import (
    GEMINI_KEY, OPENROUTER_KEY, OPENROUTER_BASE_URL, OPENROUTER_BASE_URL_OLD,
    SILICONFLOW_KEY, COS_BASE_URL, BASE_DIR, USERS_ROOT,
)
from core.context import (
    get_current_user_id, mark_api_fatal_error,
    GEMINI_FATAL_CODES, RELAY_FATAL_CODES,
)
from core.circuit_breaker import (
    check_circuit_breaker, record_fatal_error as record_cb_fatal,
    clear_circuit_breaker_info, set_circuit_breaker_info,
    reset_route_success,
)
from core.utils import get_effective_gemini_key, get_effective_openrouter_key

API_CONFIG_FILE = os.path.join(DATA_ROOT, "configs", "api_settings.json")


def _positive_timeout_from_env(name, default):
    try:
        value = float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return float(default)
    return value if value > 0 else float(default)


GEMINI_CONNECT_TIMEOUT_SECONDS = _positive_timeout_from_env(
    "GEMINI_CONNECT_TIMEOUT_SECONDS", 15
)
GEMINI_READ_TIMEOUT_SECONDS = _positive_timeout_from_env(
    "GEMINI_READ_TIMEOUT_SECONDS", 180
)


class AIResponseText(str):
    """String-compatible response carrying transport and error metadata."""

    def __new__(
        cls,
        value,
        *,
        complete=True,
        finish_reason="",
        error_code="",
        error_message="",
        retryable=False,
        provider="",
        status_code=0,
    ):
        obj = super().__new__(cls, value or "")
        obj.complete = bool(complete)
        obj.finish_reason = finish_reason or ""
        obj.error_code = error_code or ""
        obj.error_message = error_message or ""
        obj.retryable = bool(retryable)
        obj.provider = provider or ""
        obj.status_code = int(status_code or 0)
        return obj


def ai_error_text(
    message,
    *,
    code="ai_provider_error",
    retryable=False,
    provider="",
    status_code=502,
):
    """Return a legacy-compatible string with machine-readable error metadata."""
    from core.localization import public_error, tr
    display_message = public_error(status_code, code)
    return AIResponseText(
        tr("（系统提示：{message}）", message=display_message),
        error_code=code,
        error_message=display_message,
        retryable=retryable,
        provider=provider,
        status_code=status_code,
    )


def is_ai_error_response(value):
    return bool(getattr(value, "error_code", ""))


def context_limit_error(status, body, provider):
    """Recognize input-length rejections without exposing upstream text."""
    if status not in (400, 413, 422):
        return None
    try:
        data = json.loads(body)
    except (ValueError, TypeError):
        return None
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict):
        return None
    code = error.get("code")
    message = str(error.get("message") or "").lower()
    if code in ("context_length_exceeded", "context_window_exceeded") or re.search(
        r"maximum context length|context window.{0,60}(?:exceed|too (?:long|large))|"
        r"(?:exceed|larger than).{0,60}context window|"
        r"input token count.{0,60}exceeds|prompt is too long",
        message,
    ):
        return ai_error_text("", code="context_length_exceeded", provider=provider, status_code=status)
    return None


def ai_error_payload(value):
    if not is_ai_error_response(value):
        return None
    return {
        "error": value.error_code,
        "message": value.error_message or str(value),
        "retryable": bool(value.retryable),
        "provider": value.provider or "",
        "status_code": int(value.status_code or 0),
    }


def _write_user_log(user_id, text):
    if user_id:
        log_dir = os.path.join(USERS_ROOT, str(user_id), "logs")
    else:
        log_dir = os.path.join(DATA_ROOT, "logs")
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "api.log")

    if os.path.exists(log_file):
        # Historical logs may contain bytes written under an older system
        # encoding. Preserve readable content instead of breaking the actual
        # AI request merely because the optional diagnostic log is malformed.
        with open(log_file, "r", encoding="utf-8", errors="replace") as f:
            lines = []
            for old_line in f:
                try:
                    old_record = json.loads(old_line)
                except ValueError:
                    continue
                if isinstance(old_record, dict) and set(old_record) <= {"time", "service", "message_count", "status", "status_code"}:
                    lines.append(json.dumps(old_record, ensure_ascii=False) + "\n")
    else:
        lines = []

    lines.append(text)
    if len(lines) > 200:
        lines = lines[-200:]

    with open(log_file, "w", encoding="utf-8") as f:
        f.writelines(lines)


def _get_usage_log_file(user_id=None) -> str:
    user_id = user_id or get_current_user_id()
    if user_id:
        base = os.path.join(USERS_ROOT, str(user_id), "logs")
        os.makedirs(base, exist_ok=True)
    else:
        base = os.path.join(DATA_ROOT, "logs")
    return os.path.join(base, "usage_history.json")


def log_full_prompt(service_name, messages, response_text=None, usage=None):
    """Compatibility entry point: record request metadata, never message bodies."""
    _write_request_metadata(service_name, message_count=len(messages or []), status="completed")


def _write_request_metadata(service_name, **metadata):
    record = {"time": datetime.now().isoformat(), "service": redact_sensitive(str(service_name))[:160], **metadata}
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        _write_user_log(get_current_user_id(), line)
    except Exception:
        print("[AI diagnostics] Unable to write request metadata")


def log_api_error(service_name, status_code, response_text, messages=None):
    # Upstream bodies can echo private inputs, credentials, or signed URLs.
    _write_request_metadata(service_name, status_code=status_code, status="failed")


def record_token_usage(char_id, model, input_tokens, output_tokens, total_tokens, user_id=None):
    try:
        usage_file = _get_usage_log_file(user_id)

        logs = []
        if os.path.exists(usage_file):
            with open(usage_file, "r", encoding="utf-8") as f:
                try:
                    logs = json.load(f)
                except:
                    logs = []

        new_entry = {
            "time": datetime.now().strftime("%m-%d %H:%M:%S"),
            "char_id": char_id,
            "model": model,
            "input": input_tokens,
            "output": output_tokens,
            "total": total_tokens
        }
        logs.append(new_entry)

        if len(logs) > 50:
            logs = logs[-50:]

        with open(usage_file, "w", encoding="utf-8") as f:
            json.dump(logs, f, ensure_ascii=False, indent=2)

    except Exception as e:
        print(f"Log Usage Error: {e}")


def get_relay_provider(user_id=None):
    from core.model_settings import read_config
    routes = read_config(user_id).get("routes", {})
    current_url = (routes.get("custom") or {}).get("base_url")
    if current_url:
        return current_url
    relay = routes.get("relay") or {}
    provider = relay.get("relay_provider", "old")
    if provider == "custom":
        return relay.get("relay_custom_url") or provider
    return provider


def call_openrouter(
    messages,
    char_id="unknown",
    model_name="gpt-3.5-turbo",
    user_id=None,
    max_tokens=4096,
    temperature=1,
    *, image_fallback=False,
):
    # Compatibility entry points share routing for all newly configured providers.
    from core.model_settings import load_config, model_settings_lock
    with model_settings_lock(user_id):
        route = load_config(user_id)['active_route']
        if route in ('gemini', 'relay') and not LOCAL_TEST:
            relay_provider = get_relay_provider(user_id)
            relay_key = get_effective_openrouter_key(user_id=user_id)
    if route not in ('gemini', 'relay'):
        from services.model_provider import call_provider
        return call_provider(messages, char_id=char_id, model_name=model_name,
                             user_id=user_id, max_tokens=max_tokens, temperature=temperature,
                             image_fallback=image_fallback)
    if LOCAL_TEST:
        return "【本地模拟回复 MOCK】已收到消息；未调用真实模型。"
    user_agents = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0"
    ]

    log_full_prompt(f"OpenRouter ({model_name})", messages)

    custom_url = relay_provider.startswith(("https://", "http://"))
    if custom_url:
        from core.model_settings import validate_base_url
        try:
            base_url = validate_base_url(relay_provider)
        except ValueError:
            return ai_error_text("", code="provider_request_failed", provider="relay", status_code=503)
    elif relay_provider == "old":
        base_url = OPENROUTER_BASE_URL_OLD
        print(f"--- [Debug] Using OLD relay provider: {base_url}")
    else:
        base_url = OPENROUTER_BASE_URL
        print(f"--- [Debug] Using NEW relay provider: {base_url}")

    if not base_url or not relay_key:
        return ai_error_text("relay 未配置：在界面填写用户 Key 和自定义线路，或配置 OPENROUTER_KEY 与所选 OPENROUTER_BASE_URL / OPENROUTER_BASE_URL_OLD。", code="service_not_configured", status_code=503)
    from core.model_settings import resolve_endpoint_url
    url = resolve_endpoint_url('openai_chat', base_url, action='chat')

    headers = {
        "Authorization": f"Bearer {relay_key}",
        "Content-Type": "application/json",
    }

    # 只有在使用 OpenRouter 官方渠道时，才附加 OpenRouter 要求的特定 Header（如 Referer/X-Title）
    # 避免在第三方通用中转商（如 Api2D、VG 等）中因携带非期 Origin/Referer 被 Cloudflare WAF 安全策略拦截返回 403
    if "openrouter.ai" in base_url.lower():
        headers["HTTP-Referer"] = "https://kunigami-project-api.online/"
        headers["X-Title"] = "Kunigami Project"

    final_messages = []
    system_contents = []
    for m in messages:
        if m.get('role') == 'system':
            system_contents.append(m.get('content', ''))
        else:
            final_messages.append(m)

    if system_contents:
        merged_system = {"role": "system", "content": "\n\n".join(system_contents)}
        final_messages.insert(0, merged_system)

    payload = {
        "model": model_name,
        "messages": final_messages,
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    print(f"--- [Debug] Calling Compatible API at: {url}")
    print(f"--- [Debug] Using model: {payload['model']}")

    clear_circuit_breaker_info()

    _uid = user_id or get_current_user_id()
    if _uid:
        cb = check_circuit_breaker(_uid, "relay")
        if cb:
            set_circuit_breaker_info(cb)
            return ai_error_text(
                cb["message"],
                code="circuit_breaker",
                retryable=True,
                provider="relay",
                status_code=503,
            )

    try:
        if custom_url:
            r = public_https.post_json(url, json=payload, headers=headers, timeout=(15, 300))
        else:
            r = requests.post(url, json=payload, headers=headers, timeout=300)

        if r.status_code != 200:
            log_api_error(f"OpenRouter ({model_name})", r.status_code, r.text, messages=messages)
            context_error = context_limit_error(r.status_code, r.text, "relay")
            if context_error:
                return context_error

            if r.status_code in RELAY_FATAL_CODES:
                mark_api_fatal_error("relay", r.status_code)
                if _uid:
                    cb = record_cb_fatal(_uid, "relay", r.status_code)
                    if cb:
                        set_circuit_breaker_info(cb)

            if r.status_code == 401:
                return ai_error_text("身份验证失败。请检查是否在【个人主页-账号与通知设置-openrouter】中正确填写了 API Key。", code="authentication_failed", provider="relay", status_code=401)
            elif r.status_code == 402:
                return ai_error_text("账户点数不足，请前往 API 网站充值。", code="insufficient_credits", provider="relay", status_code=402)
            elif r.status_code == 403:
                return ai_error_text("请正确填写模型代码，或检查 API Key 权限范围。", code="access_denied", provider="relay", status_code=403)
            elif r.status_code == 524:
                return ai_error_text("请求超时，AI 思考时间过长。请尝试缩短当前聊天内容或精简人设设定。", code="relay_timeout", retryable=True, provider="relay", status_code=524)
            elif r.status_code == 525:
                return ai_error_text("中转服务器连接异常，请稍后再试或联系管理员。", code="relay_connection_error", retryable=True, provider="relay", status_code=525)

            # 非致命错误：提取 JSON 报错详情附加到提示中（不影响熔断计数）
            api_detail = None
            try:
                err_data = r.json()
                if isinstance(err_data, dict):
                    api_detail = err_data.get("message") or err_data.get("error", {}).get("message")
            except:
                pass

            if r.status_code == 429:
                return ai_error_text("请求过于频繁，AI 累了，请休息一分钟再聊哦。", code="rate_limited", retryable=True, provider="relay", status_code=429)
            elif r.status_code >= 500:
                detail = api_detail or f"AI 服务商目前繁忙（{r.status_code}），请稍后再试。"
                return ai_error_text(detail, code="relay_server_error", retryable=True, provider="relay", status_code=r.status_code)
            else:
                detail = api_detail or f"服务连接异常，错误码: {r.status_code}"
                return ai_error_text(detail, code="relay_http_error", provider="relay", status_code=r.status_code)

        try:
            result = r.json()
        except Exception as parse_err:
            log_api_error(f"OpenRouter ({model_name})", "JSON_PARSE_ERROR", r.text, messages=messages)
            return ai_error_text("AI 返回了无法解析的异常信号，请重试。", code="invalid_response", retryable=True, provider="relay", status_code=502)

        if "error" in result:
            err_msg = result["error"].get("message", "Unknown error")
            log_api_error(f"OpenRouter ({model_name})", "API_INTERNAL_ERROR", str(result["error"]), messages=messages)
            return ai_error_text(f"AI 服务返回内部错误: {err_msg}", code="api_internal_error", retryable=True, provider="relay", status_code=502)

        if 'usage' in result:
            usage = result['usage']
            record_token_usage(
                char_id,
                model_name,
                usage.get('prompt_tokens', 0),
                usage.get('completion_tokens', 0),
                usage.get('total_tokens', 0)
            )

        if "choices" not in result or len(result["choices"]) == 0:
            print(f"⚠️ [Empty Response] API 返回了空列表。")
            return ai_error_text("AI 暂时陷入了沉思，请换个话题试试。", code="empty_response", retryable=True, provider="relay", status_code=502)


        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            print(f"⚠️ [Parse Error] 无法解析响应结构: {e}")
            return ai_error_text("数据结构解析失败，请重试。", code="response_parse_error", retryable=True, provider="relay", status_code=502)

        finish_reason = result["choices"][0].get("finish_reason", "")
        if finish_reason and finish_reason != "stop":
            print(f"⚠️ [Truncation] OpenRouter finish_reason={finish_reason}, 回复可能被截断 (max_tokens={max_tokens})")

        log_full_prompt(f"OpenRouter ({model_name})", messages, response_text=content)

        if _uid:
            reset_route_success(_uid, "relay")
        return AIResponseText(
            content,
            complete=not finish_reason or finish_reason == "stop",
            finish_reason=finish_reason,
        )

    except requests.exceptions.Timeout:
        return ai_error_text("连接 AI 服务器超时，对方思考得太久了，请稍后重试。", code="ai_timeout", retryable=True, provider="relay", status_code=504)
    except Exception as e:
        print(f"[ERROR] API 调用异常: {e}\n{traceback.format_exc()}")
        return ai_error_text("网络链路不稳定，请稍后再试。", code="network_error", retryable=True, provider="relay", status_code=502)


def call_gemini(
    messages,
    char_id="unknown",
    model_name="gemini-2.0-flash",
    user_id=None,
    temperature=1,
    max_tokens=4096,
    *,
    service_key=False,
    image_fallback=False,
):
    # Compatibility entry points share routing for all newly configured providers.
    from core.model_settings import load_config
    route = load_config(user_id)['active_route']
    if not service_key and route not in ('gemini', 'relay'):
        from services.model_provider import call_provider
        return call_provider(messages, char_id=char_id, model_name=model_name,
                             user_id=user_id, max_tokens=max_tokens, temperature=temperature,
                             image_fallback=image_fallback)
    if LOCAL_TEST:
        return "【本地模拟回复 MOCK】已收到消息；未调用真实模型。"
    base_url = (os.getenv("GEMINI_BASE_URL", "https://generativelanguage.googleapis.com")
                if service_key else "https://generativelanguage.googleapis.com")
    api_key = (os.getenv("SAKI_SERVICE_GEMINI_API_KEY", "").strip()
               if service_key else get_effective_gemini_key(user_id=user_id))
    if service_key and not api_key:
        return ai_error_text("公共功能尚未配置 SAKI_SERVICE_GEMINI_API_KEY，请在本项目 .env 填写服务专用 Gemini Key。", code="service_not_configured", status_code=503)
    if not api_key or not base_url:
        return ai_error_text("Gemini 未配置：在界面填写用户 Key，或配置 GEMINI_API_KEY；如设置 GEMINI_BASE_URL 则不能留空。", code="service_not_configured", status_code=503)
    from core.model_settings import resolve_endpoint_url
    url = resolve_endpoint_url('gemini', base_url, action='chat', model=model_name, route=None if service_key else 'gemini')

    gemini_contents = []
    system_parts = []

    for msg in messages:
        if msg['role'] == 'system':
            system_parts.append(msg['content'])
        else:
            role = 'model' if msg['role'] == 'assistant' else 'user'
            from services.model_provider import _gemini_parts
            gemini_contents.append({"role": role, "parts": _gemini_parts(msg['content'])})

    system_instruction = None
    if system_parts:
        system_instruction = {"parts": [{"text": "\n\n".join(system_parts)}]}

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    }

    payload = {
        "contents": gemini_contents,
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens
        },
        "safetySettings": [
            {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
            {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"}
        ]
    }
    if system_instruction:
        payload["systemInstruction"] = system_instruction

    max_retries = 3
    r = None

    clear_circuit_breaker_info()
    _uid = user_id or get_current_user_id()
    if _uid:
        cb = check_circuit_breaker(_uid, "gemini")
        if cb:
            set_circuit_breaker_info(cb)
            return ai_error_text(
                cb["message"],
                code="circuit_breaker",
                retryable=True,
                provider="gemini",
                status_code=503,
            )

    for attempt in range(max_retries):
        try:
            r = requests.post(
                url,
                json=payload,
                headers=headers,
                proxies={"http": None, "https": None},
                timeout=(
                    GEMINI_CONNECT_TIMEOUT_SECONDS,
                    GEMINI_READ_TIMEOUT_SECONDS,
                ),
            )

            if r.status_code == 200:
                break

            # Only Gemini 503 is retried automatically. A long read timeout is
            # surfaced to the caller instead of restarting an expensive
            # generation several times and overrunning the browser timeout.
            if r.status_code == 503:
                if attempt < max_retries - 1:
                    sleep_time = min(8, 2 ** attempt)
                    print(f"⚠️ [Gemini {r.status_code}] 谷歌服务端临时故障。第 {attempt+1}/{max_retries} 次尝试失败，{sleep_time} 秒后自动重试...")
                    time.sleep(sleep_time)
                    continue

            # 对于其它不可恢复的状态码（如 400, 403, 429）或已达到最大重试次数，执行以下退出逻辑
            log_api_error(f"Gemini {model_name}", r.status_code, r.text, messages=messages)
            context_error = context_limit_error(r.status_code, r.text, "gemini")
            if context_error:
                return context_error

            if image_fallback and r.status_code in (400, 413, 415, 422):
                return ai_error_text("", code="image_rejected", provider="gemini", status_code=r.status_code)
            if r.status_code in GEMINI_FATAL_CODES:
                mark_api_fatal_error("gemini", r.status_code)
                if _uid:
                    cb = record_cb_fatal(_uid, "gemini", r.status_code)
                    if cb:
                        set_circuit_breaker_info(cb)

            if r.status_code == 400:
                return ai_error_text("请求参数异常（400），请联系管理员检查配置。", code="bad_request", provider="gemini", status_code=400)
            elif r.status_code == 403:
                return ai_error_text("访问被拒绝（403）。请检查是否在【个人主页-账号与通知设置-gemini】中正确填写了 API Key。", code="access_denied", provider="gemini", status_code=403)
            elif r.status_code == 429:
                return ai_error_text("请求过于频繁（429），谷歌端限制了访问频率，请发慢一点哦。", code="rate_limited", retryable=True, provider="gemini", status_code=429)
            elif r.status_code in [500, 504]:
                return ai_error_text(f"服务器响应超时或内部错误（{r.status_code}），请稍后重试。", code=f"gemini_{r.status_code}", retryable=True, provider="gemini", status_code=r.status_code)
            elif r.status_code == 503:
                return ai_error_text("谷歌服务端当前过载（503），请稍后再试。", code="gemini_503", retryable=True, provider="gemini", status_code=503)
            else:
                return ai_error_text(f"AI 暂时无法连接，错误码: {r.status_code}", code="gemini_http_error", retryable=r.status_code >= 500, provider="gemini", status_code=502 if r.status_code >= 500 else r.status_code)

        except requests.exceptions.Timeout:
            return ai_error_text(
                "AI 生成回复超时，请重试。",
                code="ai_timeout",
                retryable=True,
                provider="gemini",
                status_code=504,
            )
        except Exception as e:
            print(f"🔥 [Gemini 未知异常]: {type(e).__name__}")
            return ai_error_text("网络连接波动，请稍后再试。", code="network_error", retryable=True, provider="gemini", status_code=502)

    # 如果成功获取到了 200 响应
    if r and r.status_code == 200:
        try:
            result = r.json()
        except Exception as parse_err:
            log_api_error(f"Gemini {model_name}", "JSON_PARSE_ERROR", r.text, messages=messages)
            return ai_error_text("接收到了异常信号，请重试。", code="invalid_response", retryable=True, provider="gemini", status_code=502)

        if "error" in result:
            err_info = str(result["error"])
            log_api_error(f"Gemini {model_name}", "API_INTERNAL_ERROR", err_info, messages=messages)
            return ai_error_text(f"API 内部错误: {result['error'].get('message', 'Unknown')}", code="api_internal_error", retryable=True, provider="gemini", status_code=502)

        token_usage = result.get('usageMetadata', {})
        if token_usage:
            record_token_usage(
                char_id,
                model_name,
                token_usage.get('promptTokenCount', 0),
                token_usage.get('candidatesTokenCount', 0),
                token_usage.get('totalTokenCount', 0)
            )

        if 'candidates' not in result or not result['candidates']:
            return ai_error_text("AI 没有给出回复，请重试。", code="empty_response", retryable=True, provider="gemini", status_code=502)

        candidate = result['candidates'][0]
        text = ""

        try:
            if 'content' in candidate and 'parts' in candidate['content']:
                text = "".join(
                    str(part.get("text", ""))
                    for part in candidate['content']['parts']
                    if isinstance(part, dict) and part.get("text") is not None
                )
            else:
                finish_reason = candidate.get('finishReason', 'UNKNOWN')
                text = f"（由于系统限制，AI 无法生成此段对话。原因: {finish_reason}）"
        except (KeyError, IndexError, TypeError) as e:
            print(f"⚠️ [Gemini 解析错误]: {e}")
            return ai_error_text("回复解析失败，请重试。", code="response_parse_error", retryable=True, provider="gemini", status_code=502)

        log_full_prompt(f"Gemini Interaction ({model_name})", messages, response_text=text, usage=token_usage)

        if _uid:
            reset_route_success(_uid, "gemini")
        finish_reason = candidate.get('finishReason', '')
        return AIResponseText(
            text,
            complete=not finish_reason or finish_reason == "STOP",
            finish_reason=finish_reason,
        )


def get_model_config(task_type="chat", user_id=None):
    from core.model_settings import load_config, TASKS
    if task_type not in TASKS:
        raise ValueError("Unknown model task")
    config = load_config(user_id)
    route = config['active_route']
    return route, config['routes'][route]['models'][task_type]
