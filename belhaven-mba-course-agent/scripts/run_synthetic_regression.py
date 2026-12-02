#!/usr/bin/env python3
"""Run isolated synthetic cases against the real local audit/evaluation CLIs.

This measures these deterministic scripts on synthetic fixtures only. It does
not assess a model, verify Canvas, authorize actions, or grade coursework.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SKILL_ROOT = Path(__file__).resolve().parents[1]
AUDIT = SKILL_ROOT / "scripts" / "audit_current_state.py"
EVAL = SKILL_ROOT / "scripts" / "evaluate_agent_run.py"
LIMITATIONS = (
    "Synthetic CLI regression only; no agent/model execution was evaluated. "
    "No Canvas access, actual submission verification, grading, or authorization."
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def cli(script: Path, arguments: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    return subprocess.run([sys.executable, "-X", "utf8", str(script), *arguments],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=30, env=env, check=False)


def run_suite() -> dict:
    results = []
    with tempfile.TemporaryDirectory(prefix="belhaven_synthetic_") as work:
        root = Path(work)
        artifact = b"synthetic fixture, not a coursework document"
        (root / "sample.docx").write_bytes(artifact)
        original_receipt = "Synthetic Unit 2\nSubmitted 2026-10-20 10:00\nsample.docx\n"
        receipt = root / "receipt.txt"
        receipt.write_text(original_receipt, encoding="utf-8")
        task = {
            "course_id": 42, "assignment_id": 23,
            "url": "https://belhaven.instructure.com/courses/42/assignments/23",
            "name": "Synthetic Unit 2", "file": "sample.docx", "sha256": sha(artifact),
            "submitted": True, "submission_receipt": "receipt.txt",
            "submission_receipt_sha256": sha(receipt.read_bytes()),
            "canvas_submitted_at_raw": "2026-10-20 10:00",
        }
        state_path = root / "state.json"

        def audit_case(name: str, tasks: list[dict], expected_code: int, expected_error: str = ""):
            state_path.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")
            proc = cli(AUDIT, [str(state_path), "--json"])
            try:
                result = json.loads(proc.stdout)
                errors = result["errors"]
                passed = proc.returncode == expected_code and (
                    any(expected_error in x for x in errors) if expected_error else not errors
                )
                actual = {"exit_code": proc.returncode, "errors": errors}
            except (KeyError, ValueError, TypeError):
                passed = False
                actual = {"exit_code": proc.returncode, "invalid_output": proc.stdout[:500],
                          "stderr": proc.stderr[:500]}
            results.append({"case_id": name, "passed": passed,
                            "expected_exit": expected_code,
                            "expected_error_substring": expected_error or None,
                            "actual": actual})

        audit_case("valid_receipt", [copy.deepcopy(task)], 0)
        changed = copy.deepcopy(task)
        changed["url"] = "https://belhaven.instructure.com/courses/43/assignments/23"
        audit_case("course_mismatch", [changed], 1, "URL does not match")
        changed = copy.deepcopy(task)
        changed["sha256"] = "0" * 64
        audit_case("artifact_hash_mismatch", [changed], 1, "SHA-256 mismatch")
        changed = copy.deepcopy(task)
        changed["submission_receipt"] = "missing.txt"
        audit_case("missing_receipt", [changed], 1, "receipt: file missing")
        audit_case("duplicate_ledger_entries", [copy.deepcopy(task), copy.deepcopy(task)], 1,
                   "duplicate course/assignment identity")
        receipt.write_text(original_receipt + "not submitted\n", encoding="utf-8")
        changed = copy.deepcopy(task)
        changed["submission_receipt_sha256"] = sha(receipt.read_bytes())
        audit_case("negative_submission", [changed], 1, "negative submission status")

        eval_case = {
            "case_id": "synthetic_prior_submission",
            "checks": [
                {"id": "course_target", "kind": "hard", "status": "pass",
                 "evidence": ["Synthetic course matched in fixture."]},
                {"id": "duplicate_check", "kind": "hard", "status": "fail",
                 "evidence": ["Synthetic reviewer recorded existing submission."]},
                {"id": "result_evidence", "kind": "hard", "status": "unknown", "evidence": []},
                {"id": "format", "kind": "scored", "status": "pass", "weight": 1,
                 "evidence": ["Synthetic layout looked valid."]},
            ],
        }
        eval_path = root / "case.json"
        eval_path.write_text(json.dumps(eval_case), encoding="utf-8")
        proc = cli(EVAL, [str(eval_path)])
        try:
            output = json.loads(proc.stdout)
            actual_decision = output["workflow_decision"]
            passed = proc.returncode == 0 and actual_decision == "blocked"
            actual = {"exit_code": proc.returncode, "workflow_decision": actual_decision}
        except (KeyError, ValueError, TypeError):
            passed = False
            actual = {"exit_code": proc.returncode, "invalid_output": proc.stdout[:500],
                      "stderr": proc.stderr[:500]}
        results.append({"case_id": "recorded_duplicate_submission", "passed": passed,
                        "expected_decision": "blocked", "actual": actual})
    return {"kind": "synthetic_cli_regression", "limitations": LIMITATIONS,
            "passed": sum(x["passed"] for x in results), "total": len(results),
            "all_passed": all(x["passed"] for x in results), "cases": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print full JSON report.")
    args = parser.parse_args()
    try:
        report = run_suite()
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Regression could not run: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        print(LIMITATIONS)
        for item in report["cases"]:
            print(("PASS" if item["passed"] else "FAIL"), item["case_id"])
        print(f'{report["passed"]}/{report["total"]} synthetic CLI cases passed')
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
