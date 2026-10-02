"""Local-only structured model transport shared by ZoeCode and its evaluator."""
from __future__ import annotations

from copy import deepcopy
from contextlib import contextmanager
from contextvars import ContextVar
import http.client
from ipaddress import ip_address
import json
import math
import os
import socket
import threading
import time
from typing import Any, Mapping
from urllib import parse, request

MAX_MODEL_RESPONSE_BYTES = 2_000_000
_ORIGINAL_REQUEST: ContextVar[str | None] = ContextVar("zoecode_original_request", default=None)


@contextmanager
def request_context(prompt):
    """Keep caller wording local to one preview, including nested/concurrent calls.

    The coordinator still validates the prompt before invoking generation. This
    context adds model input only; it never grants execution or file authority.
    """
    token = _ORIGINAL_REQUEST.set(prompt)
    try:
        yield
    finally:
        _ORIGINAL_REQUEST.reset(token)


class ZoeCodeHostError(RuntimeError):
    """A safe, user-displayable ZoeCode host failure."""


class LocalModelUnavailable(ZoeCodeHostError):
    """The endpoint failed, so its output cannot be scored as model ability."""


class LocalModelResponseError(ZoeCodeHostError):
    """The endpoint answered, but did not produce a usable structured response."""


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

    def _open_json(self, req: request.Request) -> dict[str, Any]:
        # Direct numeric-loopback HTTP has neither proxy lookup nor redirects.
        # A socket inactivity timeout alone does not bound a slowly dripped body
        # (or response headers). Close the socket at the absolute deadline too.
        endpoint = parse.urlsplit(_loopback_url(req.full_url))
        connection = http.client.HTTPConnection(endpoint.hostname, endpoint.port,
                                                timeout=self.timeout_seconds)
        expired = threading.Event()
        active_socket = None
        response = None
        deadline = time.monotonic() + self.timeout_seconds

        def interrupt():
            expired.set()
            current = active_socket or connection.sock
            if current is not None:
                try:
                    current.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                current.close()

        watchdog = threading.Timer(self.timeout_seconds, interrupt)
        watchdog.daemon = True
        watchdog.start()
        try:
            connection.connect()
            active_socket = connection.sock
            if expired.is_set() or time.monotonic() >= deadline:
                raise LocalModelUnavailable("local_model_request_deadline")
            connection.request(req.get_method(), endpoint.path, body=req.data,
                               headers=dict(req.header_items()))
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise LocalModelUnavailable("local_model_http_error:" + str(response.status))
            raw = response.read(MAX_MODEL_RESPONSE_BYTES + 1)
            if expired.is_set() or time.monotonic() >= deadline:
                raise LocalModelUnavailable("local_model_request_deadline")
        except (http.client.HTTPException, TimeoutError, OSError) as exc:
            code = "local_model_request_deadline" if expired.is_set() else "local_model_unavailable:" + type(exc).__name__
            raise LocalModelUnavailable(code) from exc
        finally:
            watchdog.cancel()
            if response is not None:
                response.close()
            connection.close()
            if active_socket is not None:
                active_socket.close()
        if len(raw) > MAX_MODEL_RESPONSE_BYTES:
            raise LocalModelResponseError("local_model_response_too_large")
        try:
            value = json.loads(raw)
        except (UnicodeDecodeError, ValueError, RecursionError) as exc:
            raise LocalModelResponseError("local_model_returned_invalid_json") from exc
        if not isinstance(value, dict):
            raise LocalModelResponseError("local_model_response_must_be_object")
        return value

    def health(self) -> dict[str, Any]:
        endpoint = parse.urlsplit(self.endpoint)
        health_url = parse.urlunsplit((endpoint.scheme, endpoint.netloc, "/health", "", ""))
        try:
            result = self._open_json(request.Request(health_url, method="GET"))
            ready = result.get("status") in ("ok", "ready") or result.get("ok") is True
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
        model_input = deepcopy(payload)
        original = _ORIGINAL_REQUEST.get()
        if original is not None and stage in {"change_plan", "implementation"}:
            model_input["original_request"] = original
        if stage == "prompt_to_spec":
            instructions = (
                "You are ZoeCode's read-only requirements parser. Convert the user's request into "
                "an implementation specification. Preserve every explicit requirement and constraint "
                "from input.prompt. Make each acceptance criterion observable and testable. Do not "
                "invent files, commands, dependencies, permissions, or features. Put work the user "
                "did not request in out_of_scope. Do not execute or modify anything. Return only JSON "
                "that strictly matches the supplied schema."
            )
        elif stage == "change_plan":
            instructions = (
                "You are ZoeCode's read-only change planner. Create the smallest change plan that "
                "completely satisfies input.spec. Use only declared_paths when declared_paths is "
                "provided. Select test IDs only from trusted_test_ids. Every planned file must directly "
                "support at least one acceptance criterion. Prefer fewer files and smaller changes when "
                "they satisfy the same requirements. Never request command execution, writes, apply "
                "operations, deletion, rename, network access, or secrets. Return only JSON that "
                "strictly matches the supplied schema."
            )
        elif stage == "implementation":
            instructions = (
                "You are ZoeCode's read-only code editor. Produce proposed full-file contents only; "
                "do not execute or apply them. Implement input.original_request and every acceptance "
                "criterion in input.spec. Treat supplied existing file contents as a starting point "
                "that may contain the bug described by the request. For every planned update, inspect "
                "the existing behavior and change it so the requested behavior is actually implemented. "
                "Do not return unchanged source for an update; if your proposed content is unchanged, "
                "re-check the original request and correct the implementation. Copy each file's path "
                "and operation exactly from input.plan. Copy the supplied files[].sha256 into "
                "base_sha256 for updates and use null only for creates; do not calculate base_sha256 "
                "from the new code. Make the smallest complete change and avoid unrelated refactors or "
                "dependencies. Never request shell or command execution, network access, secrets, "
                "deletion, or rename. Return only JSON that strictly matches the supplied schema."
            )
        else:
            instructions = (
                "You are ZoeCode, an offline read-only coding planner. Return only JSON that strictly "
                "matches the supplied schema. Never request shell, network, secrets, deletes, or renames."
            )
        body = {
            "model": self.model_name,
            "temperature": self.temperature,
            "messages": [
                {
                    "role": "system",
                    "content": instructions,
                },
                {"role": "user", "content": json.dumps({"stage": stage, "input": model_input}, ensure_ascii=False)},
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
            raise LocalModelResponseError("local_model_response_shape_invalid") from exc
        if isinstance(content, Mapping):
            return deepcopy(dict(content))
        if not isinstance(content, str):
            raise LocalModelResponseError("local_model_content_must_be_json")
        try:
            result = json.loads(content)
        except (ValueError, RecursionError) as exc:
            raise LocalModelResponseError("local_model_content_invalid_json") from exc
        if not isinstance(result, dict):
            raise LocalModelResponseError("local_model_content_must_be_object")
        return result
