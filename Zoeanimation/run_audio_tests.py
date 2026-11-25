"""Run Zoe's synthetic audio regression suites and write machine-readable results.

Invoke from the ZoeOS repository root. Does not download weights or access microphones.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import unittest

TEST_MODULES = (
    "Zoeanimation.tests.test_duplex_audio",
    "Zoeanimation.tests.test_audio_learning",
    "Zoeanimation.tests.test_conversation_audio",
    "Zoeanimation.tests.test_speech_face",
    "Zoeanimation.tests.test_rig_face_targets",
    "Zoeanimation.tests.test_face_receiver",
    "Zoeanimation.tests.test_face_smoothing",
    "Zoeanimation.tests.test_autonomous_blink",
    "Zoeanimation.tests.test_gaze_tracking",
    "Zoeanimation.tests.test_context_attention",
    "Zoeanimation.tests.test_zoe_behaviour",
    "Zoeanimation.tests.test_interface_interaction",
    "Zoeanimation.tests.test_staging",
    "Zoeanimation.tests.test_staging_route",
    "Zoeanimation.tests.test_locomotion",
    "Zoeanimation.tests.test_gait_targets",
    "Zoeanimation.tests.test_gait_styles",
    "Zoeanimation.tests.test_movement_policy",
    "Zoeanimation.tests.test_movement_playback",
    "Zoeanimation.tests.test_leg_ik",
)


def run(report: Path, modules=TEST_MODULES):
    suite = unittest.TestLoader().loadTestsFromNames(modules)
    start = time.perf_counter()
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    payload = {
        "schema_version": 1,
        "tests_run": result.testsRun,
        "failures": len(result.failures),
        "errors": len(result.errors),
        "skipped": len(result.skipped),
        "successful": result.wasSuccessful() and result.testsRun > 0,
        "duration_seconds": round(time.perf_counter() - start, 3),
        "failed_tests": [str(test) for test, _ in result.failures + result.errors],
        "skipped_tests": [str(test) for test, _ in result.skipped],
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print("Audio regression report:", report)
    return 0 if payload["successful"] else 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("audio-test-results.json"))
    args = parser.parse_args()
    raise SystemExit(run(args.report))


if __name__ == "__main__":
    main()
