"""Locate atomic claim excerpts and their source passages; surface context for a reader."""
import argparse
from collections import defaultdict
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

from check_requirement_coverage import locate, read_body
from fingerprint_artifact import sha256
from verify_citations import read_json

ROLES = {"support", "qualify", "contradict", "context", "insufficient"}
SELECTOR = {"quote", "prefix", "suffix", "page"}
CONTEXT = 300


def fields(row, required, optional=()):
    if not isinstance(row, dict) or set(required) - row.keys() or row.keys() - set(required) - set(optional):
        raise ValueError(f"expected fields {sorted(required)} with optional {sorted(optional)}")


def text(row, key):
    value = row[key]
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key} must be nonblank text")
    return value


def unique_rows(rows, name):
    if not isinstance(rows, list):
        raise ValueError(f"{name} must be a list")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or "id" not in row:
            raise ValueError(f"each entry in {name} needs an id")
        key = text(row, "id")
        if key != key.strip() or key in result:
            raise ValueError(f"duplicate or untrimmed {name} id: {key}")
        result[key] = row
    return result


def digest(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
        raise ValueError("provide a full SHA-256 fingerprint")
    return value.lower()


@dataclass
class Document:
    path: Path
    expected: str
    status: str = "unreadable"
    fingerprint: str | None = None
    reader: str | None = None
    pages: list = field(default_factory=list)
    reason: str | None = None

    def read(self, change_status, draft_hash=None):
        try:
            self.fingerprint = sha256(self.path)
            if self.fingerprint != self.expected:
                self.status = change_status
                return
            if self.fingerprint == draft_hash:
                self.status = "same_as_draft"
                return
            self.pages, self.reader = read_body(self.path)
            if sha256(self.path) != self.fingerprint:
                self.status = change_status
            elif self.pages:
                self.status = "available"
        except (OSError, ValueError, BadZipFile, RuntimeError) as exc:
            self.reason = str(exc)

    def info(self, path):
        data = dict(path=path, status=self.status, sha256=self.fingerprint, expected_sha256=self.expected,
                    reader=self.reader)
        if self.reason:
            data["reason"] = self.reason
        return data


def excerpt_context(pages, spot):
    # Use the locator's newline convention and inclusive, one-based end column.
    page = spot.get("physical_page", 1)
    lines = pages[page - 1].text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first, last = spot["line"] - 1, spot["end_line"] - 1
    before = "\n".join([*lines[:first], lines[first][:spot["column"] - 1]])
    after = "\n".join([lines[last][spot["end_column"]:], *lines[last + 1:]])
    result = {"before": before[-CONTEXT:], "after": after[:CONTEXT]}
    # Keep page boundaries explicit when a following page begins with a caveat.
    if page > 1 and len(before) < CONTEXT:
        result["previous_page_end"] = pages[page - 2].text[-(CONTEXT - len(before)):]
    if page < len(pages) and len(after) < CONTEXT:
        result["next_page_start"] = pages[page].text[:CONTEXT - len(after)]
    return result


def anchor(doc, selector):
    fields(selector, {"quote"}, SELECTOR - {"quote"})
    text(selector, "quote")
    for k in ("prefix", "suffix"):
        if k in selector and not isinstance(selector[k], str):
            raise ValueError(f"{k} must be text")
    if "page" in selector and (type(selector["page"]) is not int or selector["page"] < 1):
        raise ValueError("page must be a positive physical PDF page")
    if doc is None:
        return {**selector, "status": "unknown_source"}
    if doc.status != "available":
        return {**selector, "status": doc.status}
    result = {**selector, **locate(selector, doc.pages, doc.path.suffix.lower() == ".pdf", None)}
    if result["status"] == "located":
        result["context"] = excerpt_context(doc.pages, result["location"])
    return result


def inspect_claim(row, draft, sources):
    fields(row, {"id", "draft", "evidence"})
    found = anchor(draft, row["draft"])
    if not isinstance(row["evidence"], list):
        raise ValueError("evidence must be a list")
    evidence = []
    for n, record in enumerate(row["evidence"], 1):
        fields(record, {"source_id", "role", "quote"}, SELECTOR - {"quote"})
        source_id = text(record, "source_id")
        role = text(record, "role")
        if role not in ROLES:
            raise ValueError(f"unknown evidence role: {role}")
        selector = {k: v for k, v in record.items() if k in SELECTOR}
        located = anchor(sources.get(source_id), selector)
        evidence.append(dict(evidence_id=f"E{n}", source_id=source_id, role=role, **located))
    complete = found["status"] == "located" and evidence and all(e["status"] == "located" for e in evidence)
    return {"id": row["id"], "status": "located" if complete else "needs_review", "draft": found,
            "evidence": evidence}


def report(final: Path, plan: Path):
    plan_hash = sha256(plan)
    task = read_json(plan)
    fields(task, {"final_sha256", "sources", "claims"})
    registry = unique_rows(task["sources"], "source")
    inventory = unique_rows(task["claims"], "claim")
    if not inventory:
        raise ValueError("provide at least one claim")
    draft = Document(final, digest(task["final_sha256"]))
    draft.read("draft_changed")
    documents = {}
    for k, row in registry.items():
        fields(row, {"id", "path", "sha256"})
        doc = Document(plan.parent / text(row, "path"), digest(row["sha256"]))
        doc.read("source_changed", draft.fingerprint)
        documents[k] = doc

    items = [inspect_claim(row, draft, documents) for row in inventory.values()]
    if sha256(plan) != plan_hash:
        raise ValueError("the plan changed during this inspection")
    # A shared network file can be replaced after its text was read. Invalidate
    # only the anchors relying on that snapshot; other findings keep their context.
    for key, doc in [(None, draft), *documents.items()]:
        if doc.status != "available":
            continue
        try:
            current = sha256(doc.path)
        except OSError:
            current = None
        if current == doc.fingerprint:
            continue
        doc.status = "draft_changed" if key is None else "source_changed"
        for claim in items:
            rows = [claim["draft"]] if key is None else [e for e in claim["evidence"] if e["source_id"] == key]
            for part in rows:
                for field_name in ("location", "context", "observed_locations", "sample_locations"):
                    part.pop(field_name, None)
                part["status"] = doc.status
                claim["status"] = "needs_review"
    same_bytes = defaultdict(list)
    for source_id, doc in documents.items():
        if doc.status == "available":
            same_bytes[doc.fingerprint].append(source_id)
    source_info = []
    for source_id, doc in documents.items():
        record = {"id": source_id, **doc.info(registry[source_id]["path"])}
        aliases = same_bytes.get(doc.fingerprint, [])
        if doc.status == "available" and len(aliases) > 1:
            record["same_bytes_as"] = [other for other in aliases if other != source_id]
        source_info.append(record)
    return {"status": "located" if all(c["status"] == "located" for c in items) else "needs_review",
            "semantic_support": "not_assessed", "final_sha256": draft.fingerprint, "plan_sha256": plan_hash,
            "final": draft.info(final.name),
            "sources": source_info,
            "claims": items}


def emit_json(result, output: Path | None, inputs):
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    if output is None:
        print(payload)
        return
    destination = output.resolve()
    for source in inputs:
        if source.resolve() == destination or (source.exists() and output.exists() and source.samefile(output)):
            raise ValueError("the report output must differ from each input file")
    # Replace only after a successful write, so a retry keeps the previous report.
    handle = NamedTemporaryFile(dir=output.parent, delete=False)
    pending = Path(handle.name)
    try:
        with handle:
            handle.write((payload + "\n").encode("utf-8"))
        pending.replace(output)
    finally:
        pending.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("final", type=Path)
    cli.add_argument("plan", type=Path)
    cli.add_argument("--output", type=Path, help="write the JSON report as UTF-8")
    args = cli.parse_args()
    try:
        result = report(args.final, args.plan)
        inputs = [args.final, args.plan, *(args.plan.parent / s["path"] for s in result["sources"])]
        emit_json(result, args.output, inputs)
    except (OSError, ValueError, RecursionError) as exc:
        cli.exit(2, f"Invalid claim review: {exc}\n")
    return int(result["status"] != "located")


if __name__ == "__main__":
    sys.exit(main())
