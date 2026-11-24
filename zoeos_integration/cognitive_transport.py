from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
import re
import time
from typing import Iterable
from urllib import error, request


@dataclass(frozen=True)
class CognitiveReply:
    ok: bool
    text: str = ""
    provider: str = ""
    model: str = ""
    response_id: str | None = None
    usage: dict | None = None
    error: str | None = None
    metrics: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class CognitiveTransport:
    """Renderer- and provider-neutral conversation generation contract."""

    name = "unconfigured"

    @property
    def configured(self) -> bool:
        return False

    def health(self) -> dict:
        return {"ok": False, "provider": self.name, "configured": False}

    def generate(self, messages: Iterable[dict], *, instructions: str) -> CognitiveReply:
        raise NotImplementedError


class OpenAIResponsesTransport(CognitiveTransport):
    """Minimal server-side OpenAI Responses API transport.

    No SDK dependency is required. The API key stays in the server process and
    is never sent to the browser. Set OPENAI_API_KEY to enable it.
    """

    name = "openai_responses"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        timeout: float = 90.0,
        reasoning_effort: str | None = None,
        verbosity: str | None = None,
        max_output_tokens: int | None = None,
    ):
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("ZOEOS_OPENAI_MODEL", "gpt-6-luna")
        self.base_url = (base_url or os.getenv("ZOEOS_OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.timeout = float(timeout)
        self.reasoning_effort: str | None = None
        self.verbosity: str | None = None
        self.max_output_tokens: int | None = None
        self.prompt_cache_mode: str | None = None
        self.prompt_cache_ttl: str | None = None

        # Provider-only settings must never prevent truthful no-key fallback.
        # GPT-6 / GPT-5.6 get the modern controls by default; older/custom
        # Responses-compatible models receive them only when explicitly set.
        if self.configured:
            known_modern_model = self.model.startswith(("gpt-6", "gpt-5.6"))
            reasoning_is_explicit = reasoning_effort is not None or "ZOEOS_OPENAI_REASONING_EFFORT" in os.environ
            verbosity_is_explicit = verbosity is not None or "ZOEOS_OPENAI_VERBOSITY" in os.environ

            raw_reasoning = reasoning_effort
            if raw_reasoning is None:
                raw_reasoning = os.getenv(
                    "ZOEOS_OPENAI_REASONING_EFFORT",
                    "low" if known_modern_model else "",
                )
            raw_reasoning = str(raw_reasoning).strip().lower()
            if raw_reasoning and (known_modern_model or reasoning_is_explicit):
                if raw_reasoning not in {"none", "low", "medium", "high", "xhigh", "max"}:
                    raise ValueError("invalid OpenAI reasoning effort")
                self.reasoning_effort = raw_reasoning

            raw_verbosity = verbosity
            if raw_verbosity is None:
                raw_verbosity = os.getenv(
                    "ZOEOS_OPENAI_VERBOSITY",
                    "low" if known_modern_model else "",
                )
            raw_verbosity = str(raw_verbosity).strip().lower()
            if raw_verbosity and (known_modern_model or verbosity_is_explicit):
                if raw_verbosity not in {"low", "medium", "high"}:
                    raise ValueError("invalid OpenAI verbosity")
                self.verbosity = raw_verbosity

            if known_modern_model:
                self.prompt_cache_mode = "implicit"
                self.prompt_cache_ttl = "30m"

            raw_max_output = (
                str(max_output_tokens)
                if max_output_tokens is not None
                else os.getenv("ZOEOS_OPENAI_MAX_OUTPUT_TOKENS", "1200")
            )
            raw_max_output = str(raw_max_output).strip()
            if raw_max_output:
                try:
                    self.max_output_tokens = int(raw_max_output)
                except (TypeError, ValueError) as exc:
                    raise ValueError("ZOEOS_OPENAI_MAX_OUTPUT_TOKENS must be an integer") from exc
                if not 1 <= self.max_output_tokens <= 32768:
                    raise ValueError("OpenAI max output tokens must be between 1 and 32768")

    @property
    def configured(self) -> bool:
        return bool(self.api_key.strip())

    def health(self) -> dict:
        return {
            "ok": self.configured,
            "provider": self.name,
            "configured": self.configured,
            "model": self.model,
            "base_url": self.base_url,
            "reasoning_effort": self.reasoning_effort,
            "verbosity": self.verbosity,
            "max_output_tokens": self.max_output_tokens,
            "prompt_cache_mode": self.prompt_cache_mode,
            "prompt_cache_ttl": self.prompt_cache_ttl,
            "network_probe_performed": False,
            "attachment_inputs": ["images", "pdf", "extracted_text", "sampled_video_frames"],
        }

    @staticmethod
    def _normalise_messages(messages: Iterable[dict]) -> list[dict]:
        out = []
        for item in messages:
            role = str(item.get("role", "user"))
            if role == "zoe":
                role = "assistant"
            # Trusted host instructions have their own top-level field.
            if role not in {"user", "assistant"}:
                continue
            raw_content = item.get("content", "")
            if isinstance(raw_content, list):
                content = []
                for part in raw_content:
                    if not isinstance(part, dict):
                        continue
                    part_type = part.get("type")
                    if part_type == "input_text" and isinstance(part.get("text"), str) and part["text"].strip():
                        content.append({"type": "input_text", "text": part["text"]})
                    elif role == "user" and part_type == "input_image":
                        image_url = part.get("image_url")
                        if isinstance(image_url, str) and image_url.startswith((
                            "data:image/jpeg;base64,", "data:image/png;base64,",
                            "data:image/webp;base64,", "data:image/gif;base64,",
                        )):
                            detail = part.get("detail", "auto")
                            content.append({"type": "input_image", "image_url": image_url,
                                            "detail": detail if detail in {"auto", "low", "high"} else "auto"})
                    elif role == "user" and part_type == "input_file":
                        file_data = part.get("file_data")
                        if isinstance(file_data, str) and file_data.startswith("data:application/pdf;base64,"):
                            content.append({"type": "input_file", "filename": str(part.get("filename") or "attachment.pdf")[:180],
                                            "file_data": file_data})
            else:
                content = str(raw_content).strip()
            if not content:
                continue
            out.append({"role": role, "content": content})
        return out[-24:]

    @staticmethod
    def _extract_output_text(payload: dict) -> str:
        direct = payload.get("output_text")
        if direct is not None and not isinstance(direct, str):
            raise ValueError("invalid output_text")
        output = payload.get("output")
        if output is not None and not isinstance(output, list):
            raise ValueError("invalid output")
        chunks: list[str] = []
        for item in output or []:
            if not isinstance(item, dict):
                raise ValueError("invalid output item")
            content = item.get("content")
            if content is not None and not isinstance(content, list):
                raise ValueError("invalid output content")
            for part in content or []:
                if not isinstance(part, dict):
                    raise ValueError("invalid output part")
                text = part.get("text")
                if text is not None and not isinstance(text, str):
                    raise ValueError("invalid output text")
                if text:
                    chunks.append(text)
        if direct and direct.strip():
            return direct.strip()
        return "".join(chunks).strip()

    @staticmethod
    def _safe_usage(usage: object) -> dict | None:
        """Keep token accounting without copying arbitrary provider details."""
        if not isinstance(usage, dict):
            return None
        safe = {
            name: usage[name]
            for name in ("input_tokens", "output_tokens", "total_tokens")
            if type(usage.get(name)) is int and usage[name] >= 0
        }
        for name, fields in (
            ("input_tokens_details", ("cached_tokens", "cache_write_tokens")),
            ("output_tokens_details", ("reasoning_tokens",)),
        ):
            details = usage.get(name)
            if isinstance(details, dict):
                safe[name] = {
                    field: details[field]
                    for field in fields
                    if type(details.get(field)) is int and details[field] >= 0
                }
        return safe

    def _safe_response_label(self, value: object) -> str | None:
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,256}", value):
            return None
        key = self.api_key.strip()
        if key and key in value:
            return None
        return value

    @staticmethod
    def _usage_metrics(usage: object, latency_ms: float) -> dict:
        value = usage if isinstance(usage, dict) else {}
        input_details = value.get("input_tokens_details")
        output_details = value.get("output_tokens_details")
        input_details = input_details if isinstance(input_details, dict) else {}
        output_details = output_details if isinstance(output_details, dict) else {}

        def token(name: str, source: dict) -> int | None:
            item = source.get(name)
            return item if type(item) is int and item >= 0 else None

        return {
            "latency_ms": round(latency_ms, 3),
            "input_tokens": token("input_tokens", value),
            "cached_input_tokens": token("cached_tokens", input_details),
            "cache_write_tokens": token("cache_write_tokens", input_details),
            "output_tokens": token("output_tokens", value),
            "reasoning_tokens": token("reasoning_tokens", output_details),
            "total_tokens": token("total_tokens", value),
        }

    def generate(self, messages: Iterable[dict], *, instructions: str) -> CognitiveReply:
        if not self.configured:
            return CognitiveReply(False, provider=self.name, model=self.model, error="provider_not_configured")

        payload = {
            "model": self.model,
            "instructions": instructions,
            "input": self._normalise_messages(messages),
        }
        if self.prompt_cache_mode is not None:
            payload["prompt_cache_options"] = {
                "mode": self.prompt_cache_mode,
                "ttl": self.prompt_cache_ttl,
            }
        if self.reasoning_effort is not None:
            payload["reasoning"] = {"effort": self.reasoning_effort}
        if self.verbosity is not None:
            payload["text"] = {"verbosity": self.verbosity}
        if self.max_output_tokens is not None:
            payload["max_output_tokens"] = self.max_output_tokens
        raw = json.dumps(payload).encode("utf-8")
        started = time.perf_counter()
        try:
            req = request.Request(
                self.base_url + "/responses",
                data=raw,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with request.urlopen(req, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            latency_ms = (time.perf_counter() - started) * 1000
            # Provider error bodies can echo credentials. Reports are shareable.
            status = exc.code if type(exc.code) is int and 100 <= exc.code <= 599 else "unknown"
            try:
                exc.close()
            except Exception:
                pass
            return CognitiveReply(
                False,
                provider=self.name,
                model=self.model,
                error=f"provider_http_error:{status}",
                metrics=self._usage_metrics(None, latency_ms),
            )
        except ValueError:
            latency_ms = (time.perf_counter() - started) * 1000
            return CognitiveReply(
                False,
                provider=self.name,
                model=self.model,
                error="provider_invalid_response",
                metrics=self._usage_metrics(None, latency_ms),
            )
        except Exception:
            latency_ms = (time.perf_counter() - started) * 1000
            return CognitiveReply(
                False,
                provider=self.name,
                model=self.model,
                error="provider_error:transport_failure",
                metrics=self._usage_metrics(None, latency_ms),
            )

        latency_ms = (time.perf_counter() - started) * 1000
        if not isinstance(body, dict):
            return CognitiveReply(
                False,
                provider=self.name,
                model=self.model,
                error="provider_invalid_response",
                metrics=self._usage_metrics(None, latency_ms),
            )
        usage = self._safe_usage(body.get("usage"))
        metrics = self._usage_metrics(usage, latency_ms)
        metadata = {
            "provider": self.name,
            "model": self._safe_response_label(body.get("model")) or self.model,
            "response_id": self._safe_response_label(body.get("id")),
            "usage": usage,
            "metrics": metrics,
        }
        status = body.get("status")
        if status is not None and status != "completed":
            failure = "provider_invalid_response"
            if isinstance(status, str):
                failure = {
                    "failed": "provider_response_failed",
                    "incomplete": "provider_response_incomplete",
                    "cancelled": "provider_response_cancelled",
                    "queued": "provider_response_not_completed",
                    "in_progress": "provider_response_not_completed",
                }.get(status, failure)
            return CognitiveReply(False, error=failure, **metadata)
        if body.get("error") is not None:
            return CognitiveReply(False, error="provider_response_error", **metadata)
        try:
            text = self._extract_output_text(body)
        except ValueError:
            return CognitiveReply(False, error="provider_invalid_response", **metadata)
        if not text:
            return CognitiveReply(
                False,
                error="provider_returned_no_text",
                **metadata,
            )
        return CognitiveReply(
            True,
            text=text,
            **metadata,
        )


class LocalFallbackTransport(CognitiveTransport):
    """Truthful no-network fallback used when no model provider is configured."""

    name = "local_fallback"

    @property
    def configured(self) -> bool:
        return True

    def health(self) -> dict:
        return {
            "ok": True,
            "provider": self.name,
            "configured": True,
            "limited": True,
            "reason": "external_cognitive_provider_not_configured",
        }

    def generate(self, messages: Iterable[dict], *, instructions: str) -> CognitiveReply:
        last = ""
        attachments = []
        for item in messages:
            if item.get("role") == "user":
                content = item.get("content", "")
                if isinstance(content, list):
                    last = "\n".join(part.get("text", "") for part in content if isinstance(part, dict) and part.get("type") == "input_text").strip()
                else:
                    last = str(content).strip()
                attachments = item.get("attachments") or []
        if not last:
            return CognitiveReply(False, provider=self.name, error="empty_message")
        if attachments:
            names = ", ".join(json.dumps(str(item.get("filename") or "attachment"), ensure_ascii=False) for item in attachments)
            return CognitiveReply(
                False,
                text=f"I received {names}. The Cognitive Core model is not configured on this machine, so I can’t analyze their contents yet. "
                     "Use a ready, connected local skill for attachment analysis.",
                provider=self.name, model="local-fallback", error="attachment_analysis_provider_not_configured",
            )
        text = (
            "I’m Zoe, the AI agent in ZoeOS. I’m currently in local fallback mode: only ready, connected "
            "skills can execute, and the full Cognitive Core model is not configured on this machine yet. "
            "Provision a compatible local language model to enable model-backed reasoning and conversation."
        )
        return CognitiveReply(True, text=text, provider=self.name, model="local-fallback")


def default_transport() -> CognitiveTransport:
    """Local-only default; host provisioning never implies cloud consent."""
    from .local_llama_transport import LocalLlamaTransport

    executable = os.getenv("ZOEOS_LOCAL_LLAMA_EXECUTABLE", "").strip()
    model = os.getenv("ZOEOS_LOCAL_LLAMA_MODEL", "").strip()
    registry = os.getenv("ZOEOS_LOCAL_MODEL_REGISTRY", "").strip()
    if registry:
        from .local_memory_probe import available_ram_mib
        from .local_model_registry import load_model_registry
        from .local_model_selection import select_model

        try:
            selected = select_model(
                load_model_registry(registry),
                task="conversation",
                available_ram_mib=available_ram_mib(),
            )
        except (OSError, ValueError, KeyError, TypeError):
            selected = None
        # A configured registry is authoritative: never bypass its RAM budget.
        model = str(selected.path) if selected is not None else ""
    if executable and model:
        local = LocalLlamaTransport(executable, model)
        if local.configured:
            return local
    return LocalFallbackTransport()
