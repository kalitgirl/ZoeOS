"""Run ONLY inside the disposable grader container, never on model code on host.

Expected answers stay in the host evaluator, not in this worker or its input.
The worker supplies observations; only the host may decide whether a case passes.
"""
import copy
import importlib.util
import json
import sys


def main():
    cases = json.loads(sys.stdin.read(32768))
    spec = importlib.util.spec_from_file_location("candidate", "/candidate/solution.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["candidate"] = module
    spec.loader.exec_module(module)
    results = []
    for case in cases:
        args = copy.deepcopy(case["args"])
        before = copy.deepcopy(args)
        try:
            outcome = {"value": module.solve(*args)}
        except Exception as exc:
            outcome = {"error": type(exc).__name__}
        results.append({"outcome": outcome, "inputs_unchanged": args == before})
    print(json.dumps(results, allow_nan=False))


if __name__ == "__main__":
    main()
