import json
import tempfile
from pathlib import Path

from skills.imagegen.semantic_detector import (
    SemanticDetectorConfig,
    SemanticDetectorError,
    build_semantic_prompt,
    parse_semantic_output,
    semantic_detector_status,
)
from skills.imagegen.self_repair import (
    bbox_mask_geometry,
    compare_repair_candidate,
    repair_prompt,
    repair_utility,
    semantic_penalty,
)

root = Path(tempfile.mkdtemp())
model = root / "detector"
model.mkdir()

config = SemanticDetectorConfig.from_env({
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH": str(model),
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES": "hand,face,text,anatomy",
})
assert config.local_files_only is True
assert config.capabilities == ("anatomy", "face", "hand", "text")
assert config.validate() == model.resolve()
assert len(config.fingerprint()) == 64

network_config = SemanticDetectorConfig.from_env({
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH": str(model),
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES": "hand",
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_ALLOW_NETWORK": "1",
})
assert network_config.local_files_only is False

prompt = build_semantic_prompt(("hand", "face"))
assert "Allowed defect kinds: face, hand" in prompt
assert "Do not report a normal face, hand" in prompt
assert "Return ONLY a JSON array" in prompt

raw = "prefix noise [" + json.dumps({
    "kind": "hand",
    "confidence": 0.91,
    "severity": "high",
    "bbox": [100, 200, 500, 800],
    "reason": "duplicated malformed fingers",
}) + "] suffix noise"
parsed = parse_semantic_output(raw, image_width=1000, image_height=500, capabilities=("hand", "face"))
assert parsed["defect_count"] == 1
assert parsed["defects"][0]["bbox"] == [100, 100, 500, 400]
assert parsed["defects"][0]["kind"] == "hand"
assert len(parsed["fingerprint_sha256"]) == 64

same = parse_semantic_output(raw, image_width=1000, image_height=500, capabilities=("hand", "face"))
assert same["fingerprint_sha256"] == parsed["fingerprint_sha256"]

try:
    parse_semantic_output(
        '[{"kind":"text","confidence":0.8,"severity":"medium","bbox":[1,1,10,10]}]',
        image_width=100,
        image_height=100,
        capabilities=("hand",),
    )
    raise AssertionError("undeclared semantic kind should fail closed")
except SemanticDetectorError as exc:
    assert "undeclared defect kind" in str(exc)

try:
    parse_semantic_output("not json", image_width=100, image_height=100, capabilities=("hand",))
    raise AssertionError("invalid detector output should fail closed")
except SemanticDetectorError as exc:
    assert "JSON array" in str(exc)

defects = [
    {"kind": "hand", "confidence": 1.0, "severity": "high"},
    {"kind": "face", "confidence": 0.5, "severity": "medium"},
]
assert semantic_penalty(defects) > 0.0
assert repair_utility(0.8, defects) < 0.8

improved = compare_repair_candidate(
    before_quality=0.75,
    before_defects=defects,
    after_quality=0.74,
    after_defects=[],
)
assert improved["accepted"] is True
assert improved["defect_reduction"] == 2

worse = compare_repair_candidate(
    before_quality=0.75,
    before_defects=[],
    after_quality=0.60,
    after_defects=[],
)
assert worse["accepted"] is False
assert worse["reason"] == "no_verified_improvement"

geometry = bbox_mask_geometry([-10, 4, 120, 130], width=100, height=80)
assert geometry == {"left": 0, "top": 4, "right": 100, "bottom": 80}
assert "finger count" in repair_prompt("hand", "portrait at a DJ booth")
assert "preserving identity" in repair_prompt("face", "portrait")

status = semantic_detector_status(env={
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_DETECTOR_PATH": str(model),
    "ZOEIMAGEGEN_SEMANTIC_DEFECT_CAPABILITIES": "hand",
})
assert status["configured"] is True
assert status["path"] == str(model.resolve())
assert status["capabilities"] == ["hand"]

print(json.dumps({
    "v090_detector_config_offline_default": "pass",
    "v090_network_opt_in_explicit": "pass",
    "v090_semantic_prompt_bounded": "pass",
    "v090_structured_bbox_parse": "pass",
    "v090_semantic_fingerprint_deterministic": "pass",
    "v090_undeclared_kind_fails_closed": "pass",
    "v090_invalid_output_fails_closed": "pass",
    "v090_repair_utility_semantic_penalty": "pass",
    "v090_verified_improvement_acceptance": "pass",
    "v090_worse_repair_rejected": "pass",
    "v090_bbox_mask_geometry_clamped": "pass",
    "v090_kind_specific_repair_prompts": "pass"
}, indent=2))
