"""Translate image pipeline failures without logging user or provider content."""
import logging
import time

from flask import jsonify


class VisionFailure(Exception):
    def __init__(self, reason, diagnostics):
        super().__init__(reason)
        self.reason = reason
        self.diagnostics = diagnostics


def _vision_error(reason, upstream):
    if reason == "circuit_breaker":
        return 503, "识图线路暂时停用，请检查 API 设置。"
    if upstream == 429:
        return 429, "识图请求过于频繁，请稍后重试。"
    if reason == "ai_timeout" or upstream in (408, 504, 524):
        return 504, "识图请求超时，请稍后重试。"
    if upstream in (401, 403):
        return 502, "识图服务拒绝访问，请检查 API 密钥和模型权限。"
    if upstream == 402:
        return 402, "服务余额不足，请检查账户。"
    if upstream in (400, 404, 413, 422):
        return 422, "识图服务拒绝了请求，请检查所选模型是否可用并支持图片。"
    if reason == "empty_response":
        return 502, "识图服务未返回描述，请重试或填写手动描述。"
    if reason == "provider_request_failed" and upstream is None:
        return 503, "无法连接识图服务，请检查 API 设置后重试。"
    return 502, "识图服务暂时不可用，请稍后重试或填写手动描述。"


def image_failure_response(stage, started, exc=None, *, image_index=None):
    diagnostics = exc.diagnostics if isinstance(exc, VisionFailure) else {}
    upstream = diagnostics.get("upstream_status")
    reason = exc.reason if isinstance(exc, VisionFailure) else stage + "_failed"
    if stage == "vision":
        code = "vision_failed"  # Existing clients use this to offer manual description.
        status, message = _vision_error(reason, upstream)
    elif stage == "decode":
        code, status, message = "image_processing_failed", 400, "无法处理图片，请选择有效的图片文件。"
    else:
        code, status, message = "image_storage_failed", 503, "图片存储失败，请稍后重新上传。"
    logging.getLogger(__name__).warning(
        "image_upload stage=%s reason=%s protocol=%s upstream_status=%s elapsed_ms=%d",
        stage, reason, diagnostics.get("protocol", "-"), upstream,
        round((time.monotonic() - started) * 1000),
    )
    payload = {"code": code, "error": message}
    if image_index is not None:
        payload["image_index"] = image_index
    return jsonify(payload), status
