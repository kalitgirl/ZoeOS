"""Trusted host bridge for the versioned, local-only ZoeCode module."""

from __future__ import annotations

from copy import deepcopy
from http.cookies import SimpleCookie
from ipaddress import ip_address
import importlib.util
import json
import os
from pathlib import Path
import secrets
import sys
from threading import RLock
from typing import Any, Mapping
from urllib import error, parse, request

from zoeos_integration.evolution_executor import EvolutionExecutorBridge, MAX_PREPARED_TEST_SECONDS, require
from skills.evolution.safe_evolution_proposal_engine import fingerprint
from skills.evolution.runtime_store import check_path
from zoeos_integration.project_state_snapshot import ProjectStateSnapshot


MAX_MODEL_RESPONSE_BYTES = 2_000_000
_CODING_LOAD_LOCK = RLock()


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
    if not parsed.port:
        raise ZoeCodeHostError("local_model_url_port_required")
    path = parsed.path.rstrip("/")
    if not path:
        path = "/v1/chat/completions"
    return parse.urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class LocalStructuredModel:
    """Bounded llama.cpp-compatible JSON-schema client with no API key path."""

    def __init__(self, endpoint: str | None = None, *, timeout_seconds: float = 120.0):
        self.endpoint = _loopback_url(endpoint or os.getenv(
            "ZOEOS_LOCAL_MODEL_URL", "http://127.0.0.1:8089/v1/chat/completions"
        ))
        self.timeout_seconds = max(1.0, min(float(timeout_seconds), 600.0))
        self.model_name = os.getenv("ZOEOS_LOCAL_CODING_MODEL", "zoecode-local")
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
            "temperature": 0.1,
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
        req = request.Request(
            self.endpoint,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        response = self._open_json(req)
        try:
            content = response["choices"][0]["message"]["content"]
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


def _coding_snapshot(project_root, module_root):
    paths = [project_root / "modules/ZoeCode/CURRENT.json",
             module_root / "TRUSTED_EXECUTION_TEST_REGISTRY.json"]
    paths += sorted((module_root / "zoeos_integration/coding").rglob("*.py"))
    for path in paths:
        check_path(path)
    return ProjectStateSnapshot(project_root).capture([p.relative_to(project_root).as_posix() for p in paths])


def _load_coding_module(project_root: Path):
    with _CODING_LOAD_LOCK:
        return _load_coding_module_locked(project_root)


def _load_coding_module_locked(project_root: Path):
    pointer_path = project_root / "modules" / "ZoeCode" / "CURRENT.json"
    try:
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        version = str(pointer["version"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ZoeCodeHostError("zoecode_current_pointer_invalid") from exc
    expected = Path("modules") / "ZoeCode" / ("v" + version)
    if Path(str(pointer.get("path", ""))) != expected:
        raise ZoeCodeHostError("zoecode_current_pointer_path_mismatch")
    package_dir = project_root / expected / "zoeos_integration" / "coding"
    init_path = package_dir / "__init__.py"
    if not init_path.is_file():
        raise ZoeCodeHostError("zoecode_version_package_missing")
    source_snapshot = _coding_snapshot(project_root, package_dir.parents[1])
    name = "_zoeos_versioned_zoecode_" + fingerprint(str(package_dir.resolve()))
    cached = sys.modules.get(name)
    if cached is not None:
        if cached.__zoeos_source_snapshot__ != source_snapshot:
            raise ZoeCodeHostError("coding_runtime_changed_restart_required")
        return cached, package_dir.parents[1], source_snapshot
    spec = importlib.util.spec_from_file_location(name, init_path, submodule_search_locations=[str(package_dir)])
    if spec is None or spec.loader is None:
        raise ZoeCodeHostError("zoecode_version_package_unloadable")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
        if _coding_snapshot(project_root, package_dir.parents[1]) != source_snapshot:
            raise ZoeCodeHostError("coding_runtime_changed_restart_required")
        module.__zoeos_source_snapshot__ = source_snapshot
    except Exception:
        for loaded in list(sys.modules):
            if loaded == name or loaded.startswith(name + "."):
                sys.modules.pop(loaded, None)
        raise
    return module, package_dir.parents[1], source_snapshot


def _prepared_executor_type(coding):
    class PreparedEvolutionExecutor(coding.ApprovedCodingExecutor):
        """Extend approval material without changing the published coding module.

        The parent signs this material with its existing short-lived HMAC and
        compares it again before execution. Request identity alone is not the
        evidence binding: every byte of the preparation is included as well.
        """
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            executor = self

            class PreparedRepository(type(self._repository)):
                def assert_unchanged(self, snapshots):
                    super().assert_unchanged(snapshots)
                    check = getattr(executor, "_prepared_provenance_check", None)
                    if check is not None:
                        # The published executor calls this after staging
                        # cleanup, before its backup/rollback/write block.
                        # Reject here so denial cannot even rewrite backups.
                        check()

            self._repository = PreparedRepository(self._repository.root, self._runtime_policy)

        def _approved_material(self, preview):
            material = super()._approved_material(preview)
            binding = preview.get("evolution_binding")
            if EvolutionExecutorBridge.is_prepared(binding):
                EvolutionExecutorBridge.validate_binding(binding)
                original = preview.get("evolution_preview_request_id")
                require(isinstance(original, str) and original.startswith("zoecode_"),
                        "evolution_preview_identity_invalid")
                require(preview["request_id"] == "zoecode_" + fingerprint({"request": original, "binding": binding})[:24],
                        "evolution_preview_binding_changed")
                material["evolution_binding"] = deepcopy(binding)
            return material

        def _run_tests(self, stage, test_ids):
            result = super()._run_tests(stage, test_ids)
            check = getattr(self, "_prepared_provenance_check", None)
            if check is not None:
                # Recheck the full original tree/scope after potentially slow
                # staged tests. The repository hook repeats this after cleanup.
                check()
                require(sorted(row.get("test_id") for row in result) == sorted(test_ids)
                        or any(row.get("passed") is not True for row in result),
                        "evolution_execution_tests_incomplete")
            return result

    return PreparedEvolutionExecutor


class ZoeCodeHost:
    """Own preview storage, approval issuance, staged execution, and receipts."""

    def __init__(self, project_root: str | os.PathLike[str], model: LocalStructuredModel | None = None,
                 *, required_test_bindings: Mapping[str, list[str]] | None = None):
        self.project_root = Path(project_root).resolve()
        coding, module_root, self._coding_source = _load_coding_module(self.project_root)
        self._coding_module_root = module_root
        execution_registry = json.loads(
            (module_root / "TRUSTED_EXECUTION_TEST_REGISTRY.json").read_text(encoding="utf-8")
        )
        preview_registry = deepcopy(execution_registry)
        preview_registry["execution_enabled"] = False
        self.model = model or LocalStructuredModel()
        self.coordinator = coding.CodingPreviewCoordinator(
            self.project_root, self.model.generate, trusted_tests=preview_registry
        )
        self.executor = _prepared_executor_type(coding)(
            self.project_root, secrets.token_bytes(32), execution_registry
        )
        self.store = coding.CodingProposalStore(ttl_seconds=600, max_pending=8)
        self.ledger = coding.CodingReceiptLedger(
            self.project_root / ".zoeos_runtime" / "zoecode_receipts.jsonl"
        )
        self.evolution = EvolutionExecutorBridge(self.project_root)
        # Trusted host configuration, never a model/chat supplied mapping. Unknown
        # natural-language requirements have no implicit compile-test fallback.
        if required_test_bindings is not None and not isinstance(required_test_bindings, Mapping):
            raise ZoeCodeHostError("evolution_required_test_mapping_invalid")
        self._required_test_bindings = deepcopy(dict(required_test_bindings or {}))
        self._lock = RLock()
        self._check_coding_runtime()

    def _check_coding_runtime(self):
        if _coding_snapshot(self.project_root, self._coding_module_root) != self._coding_source:
            raise ZoeCodeHostError("coding_runtime_changed_restart_required")

    def health(self, *, probe_model: bool = True) -> dict[str, Any]:
        try:
            self._check_coding_runtime()
            runtime_source = {"ok": True}
        except (ValueError, OSError, ZoeCodeHostError):
            runtime_source = {"ok": False, "error": "coding_runtime_changed_restart_required"}
        return {
            "ok": runtime_source["ok"],
            "component": "zoecode_host",
            "component_version": "1.0.0",
            "mode": "local_preview_then_owner_approval",
            "api_keys_required": False,
            "cloud_fallback": False,
            "pending_proposals": self.store.count(),
            "runtime_source": runtime_source,
            "model": self.model.health() if probe_model else {"endpoint": self.model.endpoint, "probed": False},
            "preview": self.coordinator.health(),
            "executor": self.executor.health(),
            "receipts": self.ledger.verify(),
        }

    def preview(self, prompt: str, declared_paths: list[str] | None = None) -> dict[str, Any]:
        with self._lock:
            self._check_coding_runtime()
            result = self.coordinator.preview(prompt, declared_paths=declared_paths)
            result["apply_supported"] = True
            pending = self.store.put(result)
            result["host_apply"] = pending
            return result

    def apply(self, request_id: str, *, confirmed: bool) -> dict[str, Any]:
        if confirmed is not True:
            raise ZoeCodeHostError("explicit_confirmation_required")
        with self._lock, self.evolution.lock():
            self._check_coding_runtime()
            self.evolution.receipts()
            preview = self.store.claim(request_id)
            binding = preview.get("evolution_binding")
            if binding is not None:
                if self.evolution.is_prepared(binding):
                    # Fixed order: host -> executor handoff -> journal. The
                    # same journal lock excludes CI writers through application.
                    with self.evolution.journal_lock():
                        self._check_prepared_policy(binding, preview)
                        self.evolution.preflight(request_id, binding)
                        expected_tree = self.evolution.validate_preview(binding, preview)
                        self.executor._prepared_provenance_check = lambda: self._recheck_prepared(binding, preview)
                        try:
                            return self._apply(preview, binding=binding, expected_tree=expected_tree)
                        finally:
                            self.executor._prepared_provenance_check = None
                else:
                    self.evolution.preflight(request_id, binding)
                    expected_tree = self.evolution.validate_preview(binding, preview)
                    return self._apply(preview, binding=binding, expected_tree=expected_tree)
            return self._apply(preview)

    def preview_evolution(self, proposal: dict, *, repository: str, declared_paths: list[str] | None = None) -> dict[str, Any]:
        """Trusted-host entry only; the usual owner must still review/approve the diff.

        No HTTP/chat route accepts this binding. The retained proposal supplies
        planning context, never execution permission or a claim of completed tests.
        """
        with self._lock:
            self._check_coding_runtime()
            binding = self.evolution.prepare(proposal, repository)
            selected = binding["proposal"]["selected_candidate"]
            prompt = (selected["title"] + "\n" + selected["summary"] + "\nRequired tests:\n" +
                      "\n".join(selected["required_tests"]) + "\nRollback: " + selected["rollback_plan"])
            result = self.coordinator.preview(prompt, declared_paths=declared_paths)
            self.evolution.validate_preview(binding, result)
            result["request_id"] = "zoecode_" + fingerprint({"request": result["request_id"], "binding": binding})[:24]
            result["evolution_binding"] = binding
            result["apply_supported"] = True
            result["host_apply"] = self.store.put(result)
            return result

    def _check_prepared_policy(self, binding, preview):
        require(binding["test_registry_fingerprint"] == fingerprint(self.executor._tests),
                "evolution_test_registry_changed")
        requirements = binding["proposal"]["selected_candidate"]["required_tests"]
        mapping = self.evolution._required_tests(binding["proposal"], {
            name: self._required_test_bindings[name] for name in requirements if name in self._required_test_bindings
        })
        require(mapping == binding["required_test_bindings"], "evolution_required_test_mapping_changed")
        ids = [row.get("test_id") for row in preview.get("test_preview", [])]
        require(all(isinstance(item, str) and item in self.executor._tests for item in ids),
                "evolution_required_test_untrusted")
        require(sum(self.executor._tests[item]["timeout_seconds"] for item in ids) <= MAX_PREPARED_TEST_SECONDS,
                "evolution_required_test_time_limit")

    def _recheck_prepared(self, binding, preview):
        self._check_coding_runtime()
        self._check_prepared_policy(binding, preview)
        self.evolution.validate_preview(binding, preview)

    def preview_prepared_evolution(self, preparation: dict, *, repository: str,
                                   declared_paths: list[str] | None = None) -> dict[str, Any]:
        """Trusted host-only full-envelope preview; owner confirmation is separate.

        The journal path and full source scope are host constants. Requirements
        must have explicit trusted test mappings configured when creating host.
        """
        with self._lock:
            self._check_coding_runtime()
            binding = self.evolution.prepare_prepared(
                preparation, repository, self._required_test_bindings, self.executor._tests)
            selected = binding["proposal"]["selected_candidate"]
            required_ids = sorted({item for ids in binding["required_test_bindings"].values() for item in ids})
            prompt = (selected["title"] + "\n" + selected["summary"] + "\nRequired tests:\n" +
                      "\n".join(selected["required_tests"]) + "\nRequired trusted test IDs:\n" +
                      "\n".join(required_ids) + "\nRollback: " + selected["rollback_plan"])
            result = self.coordinator.preview(prompt, declared_paths=declared_paths)
            self._recheck_prepared(binding, result)
            result["evolution_preview_request_id"] = result["request_id"]
            result["request_id"] = "zoecode_" + fingerprint({"request": result["request_id"], "binding": binding})[:24]
            result["evolution_binding"] = binding
            result["apply_supported"] = True
            result["host_apply"] = self.store.put(result)
            return result

    def register_evolution_change(self, request_id: str, *, candidate_head_sha: str) -> dict[str, Any]:
        """Trusted post-commit hook. Verifies an existing commit; never creates one."""
        with self._lock:
            return self.evolution.register(request_id, candidate_head_sha)

    def _apply(self, preview, *, binding=None, expected_tree=None):
        # Approval issuance and the executor remain the existing authority path.
        approval = self.executor.issue_approval(preview)
        result = self.executor.apply(preview, approval)
        try:
            receipt = self.ledger.append(result)
        except (ValueError, OSError) as exc:
            # Execution already finished. Preserve the actual mutation/test
            # result, but grant no registration without its durable receipt.
            result["receipt"] = {"state": "retention_failed", "error_class": type(exc).__name__}
            if binding is not None:
                result["evolution_registration"] = {"state": "retention_failed", "error_class": type(exc).__name__}
            return result
        result["receipt"] = {
            "sequence": receipt["sequence"],
            "record_hash": receipt["record_hash"],
        }
        if binding is not None:
            result["evolution_registration"] = {"state": "not_applied"}
            if result.get("ok") is True and result.get("applied") is True:
                try:
                    self.evolution.retain(preview, binding, expected_tree, approval, result, receipt)
                    result["evolution_registration"] = {"state": "awaiting_candidate_commit"}
                except (ValueError, OSError) as exc:
                    # Files were applied. Do not imply rollback or invite an
                    # apply replay when only handoff retention has failed.
                    result["evolution_registration"] = {"state": "retention_failed", "error_class": type(exc).__name__}
        return result


class OwnerSessionGate:
    """Limit mutation-capable ZoeCode routes to this browser on loopback."""

    cookie_name = "zoeos_owner"

    def __init__(self, token: str | None = None):
        self.token = token or secrets.token_urlsafe(32)

    @staticmethod
    def _is_loopback(value: str) -> bool:
        try:
            return ip_address(value.split("%", 1)[0]).is_loopback
        except ValueError:
            return False

    @staticmethod
    def _host_is_loopback(host_header: str, server_port: int) -> bool:
        try:
            parsed = parse.urlsplit("http://" + host_header)
            host = parsed.hostname or ""
            port = parsed.port or 80
        except ValueError:
            return False
        if host == "localhost":
            local = True
        else:
            try:
                local = ip_address(host).is_loopback
            except ValueError:
                local = False
        return local and port == server_port

    def token_from_headers(self, headers) -> str:
        header_token = str(headers.get("X-ZoeOS-Owner-Token", ""))
        if header_token:
            return header_token
        cookie = SimpleCookie()
        try:
            cookie.load(str(headers.get("Cookie", "")))
        except Exception:
            return ""
        morsel = cookie.get(self.cookie_name)
        return morsel.value if morsel is not None else ""

    def authorize(self, *, client_host: str, host_header: str, server_port: int, token: str, origin: str = "") -> bool:
        if not self._is_loopback(client_host) or not self._host_is_loopback(host_header, server_port):
            return False
        if not secrets.compare_digest(str(token), self.token):
            return False
        if origin:
            parsed = parse.urlsplit(origin)
            if parsed.scheme != "http" or not self._host_is_loopback(parsed.netloc, server_port):
                return False
        return True
