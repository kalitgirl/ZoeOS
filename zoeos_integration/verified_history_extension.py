from __future__ import annotations
from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, json

class VerifiedHistoryExtensionError(ValueError):
    pass

@dataclass(frozen=True)
class Verification:
    ok: bool
    reasons: tuple[str, ...] = ()
    def to_dict(self): return asdict(self)

def _c(v):
    return json.dumps(v, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")

def _h(b):
    return hashlib.sha256(b).hexdigest()

class VerifiedHistoryExtension:
    STATE_FILE = "zoeos_runtime_state.json"
    INDEX_FILE = "history_index.json"

    @staticmethod
    def _verify_state(state):
        s = dict(state or {}); reasons=[]
        fp = str(s.get("state_fingerprint") or "")
        material = dict(s); material.pop("state_fingerprint", None)
        if s.get("schema_version") != 1: reasons.append("state_schema_version")
        if len(fp) != 64: reasons.append("state_fingerprint_missing")
        elif _h(_c(material)) != fp: reasons.append("state_fingerprint_mismatch")
        for key in ("stable_lineage", "failed_learning", "held_candidates"):
            if not isinstance(s.get(key), list): reasons.append(key + "_must_be_list")
        return tuple(dict.fromkeys(reasons))

    def inspect_generation(self, root: Path, item):
        generation = int(item.get("generation") or 0)
        rel = str(item.get("path") or "")
        expected_sha = str(item.get("sha256") or "").lower()
        expected_state_fp = str(item.get("state_fingerprint") or "")
        reasons=[]
        if generation <= 0: reasons.append("generation_required")
        if len(expected_sha) != 64: reasons.append("indexed_sha256_required")
        if len(expected_state_fp) != 64: reasons.append("indexed_state_fingerprint_required")
        path = (root / rel).resolve()
        try: path.relative_to(root.resolve())
        except ValueError: reasons.append("indexed_path_escape")
        if path.name != self.STATE_FILE: reasons.append("indexed_state_filename_mismatch")
        if not path.is_file(): reasons.append("indexed_state_file_missing")
        if reasons:
            return {"generation":generation,"valid":False,"reasons":list(dict.fromkeys(reasons))}
        raw = path.read_bytes(); actual_sha = _h(raw)
        if actual_sha != expected_sha:
            return {"generation":generation,"valid":False,"actual_sha256":actual_sha,"reasons":["indexed_state_checksum_mismatch"]}
        try: artifact = json.loads(raw.decode("utf-8"))
        except Exception:
            return {"generation":generation,"valid":False,"actual_sha256":actual_sha,"reasons":["indexed_state_json_invalid"]}
        if artifact.get("schema_version") != 1: reasons.append("artifact_schema_version")
        if artifact.get("artifact_kind") != "zoeos_runtime_state": reasons.append("artifact_kind_mismatch")
        if int(artifact.get("generation") or 0) != generation: reasons.append("artifact_generation_mismatch")
        if artifact.get("atomic_replace_required") is not True: reasons.append("atomic_replace_contract_missing")
        if artifact.get("checksum_verification_required") is not True: reasons.append("checksum_contract_missing")
        if artifact.get("source_code_mutation_allowed") is not False: reasons.append("source_code_mutation_contract_invalid")
        if artifact.get("repository_action_allowed") is not False: reasons.append("repository_action_contract_invalid")
        state = dict(artifact.get("state") or {})
        reasons.extend(self._verify_state(state))
        state_fp = str(state.get("state_fingerprint") or "")
        if artifact.get("source_state_fingerprint") != state_fp: reasons.append("source_state_fingerprint_mismatch")
        if state_fp != expected_state_fp: reasons.append("indexed_state_fingerprint_mismatch")
        return {"generation":generation,"valid":not reasons,"actual_sha256":actual_sha,
                "actual_state_fingerprint":state_fp,"reasons":list(dict.fromkeys(reasons))}

    def prepare_extension(self, history_root, *, next_generation, component_version):
        root = Path(history_root).expanduser().resolve(); index_path = root / self.INDEX_FILE
        reasons=[]
        if not str(component_version or "").strip(): reasons.append("component_version_required")
        if int(next_generation or 0) <= 0: reasons.append("next_generation_required")
        if not index_path.is_file(): reasons.append("history_index_missing")
        if reasons: raise VerifiedHistoryExtensionError("|".join(dict.fromkeys(reasons)))
        try: index = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception as exc: raise VerifiedHistoryExtensionError("history_index_json_invalid") from exc
        reasons=[]
        if index.get("schema_version") != 1: reasons.append("history_index_schema_invalid")
        generations = list(index.get("generations") or [])
        if not generations: reasons.append("history_index_generations_required")
        seen=set()
        for item in generations:
            g=int(item.get("generation") or 0)
            if g in seen: reasons.append("history_index_duplicate_generation")
            seen.add(g)
        next_generation=int(next_generation)
        if generations and next_generation <= max(int(x.get("generation") or 0) for x in generations):
            reasons.append("next_generation_must_increase")
        if reasons: raise VerifiedHistoryExtensionError("|".join(dict.fromkeys(reasons)))
        inspections=[self.inspect_generation(root,item) for item in sorted(generations,key=lambda x:int(x.get("generation") or 0))]
        invalid=[x for x in inspections if not x["valid"]]
        if invalid:
            problem=",".join(f'{x["generation"]}:{";".join(x["reasons"])}' for x in invalid)
            raise VerifiedHistoryExtensionError("indexed_history_integrity_failure|"+problem)
        verified=[{"generation":x["generation"],"sha256":x["actual_sha256"],"state_fingerprint":x["actual_state_fingerprint"]} for x in inspections]
        out={"schema_version":1,"component_version":str(component_version),"decision_kind":"verified_history_extension_preparation",
             "verified_generation_count":len(inspections),"verified_generations":verified,
             "current_latest_generation":max(x["generation"] for x in inspections),"next_generation":next_generation,
             "all_indexed_generations_verified":True,"extension_allowed":True,"preparation_only":True,
             "file_mutation_performed":False,"repository_action_performed":False,"commands_executed":False,
             "staging_performed":False,"push_performed":False,"merge_performed":False,"promotion_performed":False}
        out["history_extension_fingerprint"]=_h(_c(out))
        return out

    @staticmethod
    def verify(p):
        p=dict(p or {}); reasons=[]
        fp=str(p.get("history_extension_fingerprint") or "")
        m=dict(p); m.pop("history_extension_fingerprint",None)
        if p.get("schema_version") != 1: reasons.append("schema_version")
        if len(fp) != 64: reasons.append("history_extension_fingerprint_missing")
        elif _h(_c(m)) != fp: reasons.append("history_extension_fingerprint_mismatch")
        if p.get("all_indexed_generations_verified") is not True: reasons.append("all_generations_verified_required")
        if p.get("extension_allowed") is not True: reasons.append("extension_allowed_required")
        if p.get("preparation_only") is not True: reasons.append("preparation_only_required")
        if int(p.get("next_generation") or 0) <= int(p.get("current_latest_generation") or 0): reasons.append("next_generation_must_increase")
        for key in ("file_mutation_performed","repository_action_performed","commands_executed","staging_performed","push_performed","merge_performed","promotion_performed"):
            if p.get(key) is not False: reasons.append(key+"_must_be_false")
        return Verification(not reasons, tuple(dict.fromkeys(reasons)))
