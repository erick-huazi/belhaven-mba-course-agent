"""Run selected course checks against one snapshot of a final Word or PDF paper."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from fingerprint_artifact import sha256
from verify_citations import read_json

TOOLS = Path(__file__).resolve().parent


def fields(record, allowed, required=()):
    if not isinstance(record, dict):
        raise ValueError("expected a JSON object")
    extra = set(record) - set(allowed)
    missing = set(required) - set(record)
    if extra or missing:
        raise ValueError(f"unknown fields {sorted(extra)}, missing fields {sorted(missing)}")


def reference(root, record, key):
    value = record[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} requires a file path")
    return (root / value).resolve()


def page_limit_args(spec, root, final):
    fields(spec, ("min_pages", "max_pages", "first_body_page", "end_heading", "to_end", "page_map",
                  "ignore_line", "engine"), ("max_pages",))
    modes = [k for k in ("end_heading", "to_end", "page_map") if k in spec]
    if len(modes) != 1 or ("to_end" in spec and spec["to_end"] is not True):
        raise ValueError("select one body boundary: end_heading, to_end=true, or page_map")
    args = [final]
    if "engine" in spec:
        if spec["engine"] not in ("auto", "pypdf", "pdfplumber"):
            raise ValueError("unknown PDF engine")
        args.extend(["--engine", spec["engine"]])
    ignored = spec.get("ignore_line", [])
    if not isinstance(ignored, list) or any(not isinstance(line, str) or not line.strip() for line in ignored):
        raise ValueError("ignore_line requires a list of confirmed running lines")
    for line in ignored:
        args.append("--ignore-line=" + line)
    for key in ("max_pages", "min_pages", "first_body_page"):
        if key in spec:
            if type(spec[key]) is not int or spec[key] < 1:
                raise ValueError(f"{key} must be a positive integer")
            args.extend(["--" + key.replace("_", "-"), str(spec[key])])
    if modes[0] == "page_map":
        return args + ["--page-map", reference(root, spec, "page_map")]
    if "first_body_page" not in spec:
        raise ValueError("supply the first physical body page")
    if modes[0] == "to_end":
        return args + ["--to-end"]
    if not isinstance(spec["end_heading"], str) or not spec["end_heading"].strip():
        raise ValueError("end_heading needs a nonempty heading")
    return args + ["--end-heading", spec["end_heading"]]


def selected(plan, root, final, original=None):
    pdf = final.suffix.lower() == ".pdf"
    extras = ("export", "appearance", "page_limit", "page_budget") if pdf else ()
    fields(plan, ("expected_sha256", "tables", "revision", "coverage", "case", "apa", "condensation", *extras))
    digest = plan.get("expected_sha256")
    if "expected_sha256" in plan and (not isinstance(digest, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", digest)):
        raise ValueError("expected_sha256 needs a full 64-character fingerprint")
    tasks = [("pdf", "check_pdf_review.py", [final])] if pdf else [("word", "check_docx_review.py", [final])]
    if "page_budget" in plan:
        tasks.append(("page_budget", "diagnose_page_budget.py", page_limit_args(plan["page_budget"], root, final)))
    if "condensation" in plan:
        spec = plan["condensation"]
        fields(spec, ("before", "mapping"), ("before", "mapping"))
        tasks.append(("condensation", "check_condensed_draft.py",
                      [reference(root, spec, "before"), final, reference(root, spec, "mapping")]))
    if "apa" in plan:
        spec = plan["apa"]
        fields(spec, ("catalog",))
        args = [final, "--catalog", reference(root, spec, "catalog")] if "catalog" in spec else [final]
        tasks.append(("apa", "review_apa.py", args))
    if "case" in plan:
        fields(plan["case"], ("plan",), ("plan",))
        tasks.append(("case", "review_case.py", [final, reference(root, plan["case"], "plan")]))
    if "export" in plan:
        spec = plan["export"]
        fields(spec, ("source",), ("source",))
        tasks.append(("export", "check_export_text.py", [reference(root, spec, "source"), final]))
    if "appearance" in plan:
        spec = plan["appearance"]
        fields(spec, ("reference", "reference_sha256"), ("reference",))
        prior = reference(root, spec, "reference")
        if original and prior.exists() and prior.samefile(original):
            raise ValueError("choose a separate, independently reviewed PDF as the appearance reference")
        args = [prior, final]
        if "reference_sha256" in spec:
            pin = spec["reference_sha256"]
            if not isinstance(pin, str) or not re.fullmatch(r"[a-fA-F0-9]{64}", pin):
                raise ValueError("reference_sha256 needs a full 64-character fingerprint")
            args.extend(["--reference-sha256", pin])
        tasks.append(("appearance", "compare_pdf_pages.py", args))
    if "page_limit" in plan:
        tasks.append(("page_limit", "check_page_limit.py", page_limit_args(plan["page_limit"], root, final)))
    tables = plan.get("tables", [])
    if not isinstance(tables, list):
        raise ValueError("tables must be a list")
    for entry in tables:
        keys = ("source", "rules", "table", "page") if pdf else ("source", "rules", "table")
        fields(entry, keys, keys)
        number = entry["table"]
        if type(number) is not int or number < 1:
            raise ValueError("table needs a one-based body table number")
        args = [reference(root, entry, "source"), final, reference(root, entry, "rules"), "--table", str(number)]
        if pdf:
            page = entry["page"]
            if type(page) is not int or page < 1:
                raise ValueError("page needs a one-based physical page number")
            tasks.append((f"page-{page}-table-{number}", "check_pdf_table.py", args + ["--page", str(page)]))
        else:
            tasks.append((f"table-{number}", "check_case_table.py", args))
    for option, script, keys in (("revision", "check_revision.py", ("feedback", "mapping", "before")),
                                 ("coverage", "check_requirement_coverage.py", ("inventory", "mapping"))):
        if option in plan:
            entry = plan[option]
            fields(entry, keys, keys)
            tasks.append((option, script, [reference(root, entry, key) for key in keys] + [final]))
    if len({name for name, _, _ in tasks}) != len(tasks):
        raise ValueError("combine checks for a body table into one rules file")
    return tasks


def execute(label, script, args):
    proc = subprocess.run([sys.executable, "-X", "utf8", "-B", str(TOOLS / script), *map(str, args)],
                          capture_output=True, encoding="utf-8", errors="replace")
    if proc.stdout.strip() and proc.returncode in (0, 1, 2):
        try:
            output = json.loads(proc.stdout)
            status = output.get("decision" if label == "page_limit" else "status") if isinstance(output, dict) else None
            if not isinstance(status, str):
                raise ValueError("no status returned")
        except ValueError as err:
            return {"name": label, "outcome": "incomplete", "error": str(err)}
        return {"name": label, "outcome": ("examined", "review", "incomplete")[proc.returncode],
                "status": status, "evidence": output}
    return {"name": label, "outcome": "incomplete", "exit_code": proc.returncode,
            "error": (proc.stderr.strip() or proc.stdout.strip() or "check did not finish")[:1200]}


def review(final, plan_path=None):
    if final.suffix.lower() not in (".docx", ".pdf"):
        raise ValueError("select a final .docx or .pdf file")
    plan = read_json(plan_path) if plan_path else {}
    base = plan_path.parent if plan_path else final.parent
    with TemporaryDirectory(prefix="mba-final-") as tmp:
        snapshot = Path(tmp) / final.name
        shutil.copyfile(final, snapshot)
        fingerprint = sha256(snapshot)
        tasks = selected(plan, base, snapshot, final)
        report = {"filename": final.name, "sha256": fingerprint,
                  "sampled_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "selected_checks": [t[0] for t in tasks],
                  "checks": [], "scope": "Local evidence from selected checks on this version."}
        expected = plan.get("expected_sha256")
        if expected and expected.lower() != fingerprint:
            return {**report, "status": "wrong_version", "expected_sha256": expected.lower()}
        report["checks"] = [execute(*task) for task in tasks]
        try:
            current_hash = sha256(final)
        except OSError as err:
            return {**report, "status": "file_unavailable", "error": str(err)}
        if current_hash != fingerprint:
            return {**report, "status": "file_changed"}
    counts = Counter(row["outcome"] for row in report["checks"])
    if counts["incomplete"]:
        status = "incomplete"
    elif counts["review"]:
        status = "needs_review"
    else:
        status = "selected_checks_passed"
    return {**report, "status": status, "counts": dict(counts)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("final", type=Path)
    parser.add_argument("--plan", type=Path, help="optional review plan; relative evidence paths use its folder")
    args = parser.parse_args()
    try:
        result = review(args.final, args.plan)
    except (OSError, TypeError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Cannot review final document: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"selected_checks_passed": 0, "needs_review": 1}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
