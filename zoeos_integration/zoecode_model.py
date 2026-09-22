"""Local-only structured model transport shared by ZoeCode and its evaluator."""
from __future__ import annotations

from copy import deepcopy
from ipaddress import ip_address
import json
import math
import os
import time
from typing import Any, Mapping
from urllib import error, parse, request

MAX_MODEL_RESPONSE_BYTES = 2_000_000


class ZoeCodeHostError(RuntimeError):
    """A safe, user-displayable ZoeCode host failure."""


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N803
        return None


def _loopback_url(value: str) -> str:
    parsed = parse.urlsplit(value)
    if parsed.scheme != "http" or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ZoeCodeHostError("local_model_url_must_be_plain_loopback_http")
    try:
        address = ip_address(parsed.hostname or "")
    except ValueError as exc:
        raise ZoeCodeHostError("local_model_url_must_use_numeric_loopback_host") from exc
    if not address.is_loopback:
        raise ZoeCodeHostError("local_model_url_must_use_numeric_loopback_host")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ZoeCodeHostError("local_model_url_port_invalid") from exc
    if not port:
        raise ZoeCodeHostError("local_model_url_port_required")
    path = parsed.path.rstrip("/")
    if not path:
        path = "/v1/chat/completions"
    return parse.urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class LocalStructuredModel:
    """Bounded llama.cpp-compatible JSON-schema client with no API key path."""

    def __init__(self, endpoint: str | None = None, *, timeout_seconds: float = 120.0,
                 model_name: str | None = None, seed: int | None = None,
                 max_tokens: int | None = None, temperature: float = 0.1):
        self.endpoint = _loopback_url(endpoint or os.getenv(
            "ZOEOS_LOCAL_MODEL_URL", "http://127.0.0.1:8089/v1/chat/completions"
        ))
        if not math.isfinite(float(timeout_seconds)) or not math.isfinite(float(temperature)):
            raise ZoeCodeHostError("model_settings_must_be_finite")
        if not 0 <= temperature <= 2:
            raise ZoeCodeHostError("invalid_temperature")
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2**31):
            raise ZoeCodeHostError("invalid_seed")
        if max_tokens is not None and (type(max_tokens) is not int or not 1 <= max_tokens <= 32768):
            raise ZoeCodeHostError("invalid_max_tokens")
        self.timeout_seconds = max(1.0, min(float(timeout_seconds), 600.0))
        self.model_name = model_name or os.getenv("ZOEOS_LOCAL_CODING_MODEL", "zoecode-local")
        self.seed, self.max_tokens, self.temperature = seed, max_tokens, temperature
        self.last_observation: dict[str, Any] = {}
        self._opener = request.build_opener(request.ProxyHandler({}), _NoRedirect())

    def _open_json(self, req: request.Request) -> dict[str, Any]:
        try:
            with self._opener.open(req, timeout=self.timeout_seconds) as response:
                raw = response.read(MAX_MODEL_RESPONSE_BYTES + 1)
        except (error.HTTPError, error.URLError, TimeoutError, OSError) as exc:
            raise ZoeCodeHostError("local_model_unavailable:" + type(exc).__name__) from exc
        if len(raw) > MAX_MODEL_RESPONSE_BYTES:
            raise ZoeCodeHostError("local_model_response_too_large")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ZoeCodeHostError("local_model_returned_invalid_json") from exc
        if not isinstance(value, dict):
            raise ZoeCodeHostError("local_model_response_must_be_object")
        return value

    def health(self) -> dict[str, Any]:
        endpoint = parse.urlsplit(self.endpoint)
        health_url = parse.urlunsplit((endpoint.scheme, endpoint.netloc, "/health", "", ""))
        try:
            result = self._open_json(request.Request(health_url, method="GET"))
            ready = result.get("status") in {"ok", "ready"} or result.get("ok") is True
        except ZoeCodeHostError as exc:
            return {
                "ok": False,
                "provider": "llama.cpp-compatible",
                "endpoint": self.endpoint,
                "api_keys_required": False,
                "external_network_access": False,
                "error": str(exc),
            }
        return {
            "ok": bool(ready),
            "provider": "llama.cpp-compatible",
            "endpoint": self.endpoint,
            "model": self.model_name,
            "api_keys_required": False,
            "external_network_access": False,
        }

    def generate(self, stage: str, payload: dict[str, Any], schema: dict[str, Any]) -> Mapping[str, Any]:
        body = {
            "model": self.model_name,
            "temperature": self.temperature,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are ZoeCode, an offline coding planner. Return only JSON that strictly "
                        "matches the supplied schema. Never request shell, network, secrets, deletes, or renames."
                    ),
                },
                {"role": "user", "content": json.dumps({"stage": stage, "input": payload}, ensure_ascii=False)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "zoecode_" + stage, "strict": True, "schema": schema},
            },
        }
        if self.seed is not None:
            body["seed"] = self.seed
        if self.max_tokens is not None:
            body["max_tokens"] = self.max_tokens
        self.last_observation = {"stage": stage, "request_seconds": None,
                                 "usage_reported_by_server": None, "finish_reason": None}
        req = request.Request(
            self.endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        started = time.perf_counter()
        try:
            response = self._open_json(req)
        finally:
            self.last_observation["request_seconds"] = time.perf_counter() - started
        usage = response.get("usage")
        if isinstance(usage, dict):
            self.last_observation["usage_reported_by_server"] = {
                key: value for key, value in usage.items()
                if key in {"prompt_tokens", "completion_tokens", "total_tokens"}
                and type(value) is int and 0 <= value < 2**40
            }
        try:
            content = response["choices"][0]["message"]["content"]
            reason = response["choices"][0].get("finish_reason")
            if reason in {"stop", "length", "content_filter", "tool_calls"}:
                self.last_observation["finish_reason"] = reason
        except (KeyError, IndexError, TypeError) as exc:
            raise ZoeCodeHostError("local_model_response_shape_invalid") from exc
        if isinstance(content, Mapping):
            return deepcopy(dict(content))
        if not isinstance(content, str):
            raise ZoeCodeHostError("local_model_content_must_be_json")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ZoeCodeHostError("local_model_content_invalid_json") from exc
        if not isinstance(result, dict):
            raise ZoeCodeHostError("local_model_content_must_be_object")
        return result
