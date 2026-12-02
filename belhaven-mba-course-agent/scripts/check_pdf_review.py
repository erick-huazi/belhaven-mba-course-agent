"""Inspect a final PDF's review annotations, interactive fields and attachment entries."""
import argparse
from collections import Counter
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys

from fingerprint_artifact import sha256


MARKUP = set(("Text FreeText Line Square Circle Polygon PolyLine Highlight Underline Squiggly "
              "StrikeOut Stamp Caret Ink Popup Redact").split())


def resolved(obj):
    return obj.get_object() if hasattr(obj, "get_object") else obj


def dictionary(obj, label):
    value = resolved(obj)
    if not isinstance(value, dict):
        raise ValueError(f"{label} is not a readable PDF dictionary")
    return value


def array(obj, label):
    value = resolved(obj)
    if not isinstance(value, list):
        raise ValueError(f"{label} is not a readable PDF array")
    return value


def file_name(obj):
    spec = resolved(obj)
    if isinstance(spec, dict):
        return str(resolved(spec.get("/UF") or spec.get("/F") or ""))
    return str(spec) if isinstance(spec, str) else ""


def attachments(catalog):
    """Read name-tree and catalog references only; never extract payload streams."""
    result = []
    if "/Names" in catalog:
        names = dictionary(catalog["/Names"], "catalog /Names")
        if "/EmbeddedFiles" in names:
            pending = [names["/EmbeddedFiles"]]
            seen = set()
            while pending:
                node = dictionary(pending.pop(), "embedded files")
                if id(node) in seen:
                    raise ValueError("repeated node in embedded-file tree")
                seen.add(id(node))
                if "/Names" in node:
                    entries = array(node["/Names"], "embedded file entries")
                    if len(entries) % 2:
                        raise ValueError("incomplete embedded file name/value pair")
                    for i in range(0, len(entries), 2):
                        result.append({"kind": "embedded_file", "name": str(resolved(entries[i])),
                                       "file_name": file_name(entries[i + 1])})
                if "/Kids" in node:
                    pending.extend(reversed(array(node["/Kids"], "embedded file children")))
                if "/Kids" not in node and "/Names" not in node:
                    raise ValueError("embedded-file tree lacks names or children")
    return result


def associated_files(obj, location):
    if "/AF" not in obj:
        return []
    return [{"kind": "associated_file", "file_name": file_name(ref), **location}
            for ref in array(obj["/AF"], "associated files")]


def field_info(obj):
    """Read inherited field attributes; expose value state without exposing the answer."""
    from pypdf.generic import NullObject

    name_parts, seen, values = [], set(), {}
    while True:
        if id(obj) in seen:
            raise ValueError("cycle in form field parent chain")
        seen.add(id(obj))
        if "/T" in obj:
            name_parts.append(str(obj["/T"]))
        for key in ("/FT", "/V", "/AS"):
            if key not in values and key in obj:
                values[key] = obj[key]
        if "/Parent" not in obj:
            break
        obj = dictionary(obj["/Parent"], "field parent")
    val = values.get("/V", values.get("/AS"))
    if val is None or isinstance(val, NullObject):
        state = "absent"
    elif val == "" or val == []:
        state = "empty"
    elif values.get("/FT") == "/Btn" and val == "/Off":
        state = "off"
    else:
        state = "present"
    return {"field": ".".join(reversed(name_parts)), "field_type": str(values.get("/FT", "")),
            "value_state": state}


def field_tree(catalog):
    if "/AcroForm" not in catalog:
        return []
    obj = dictionary(catalog["/AcroForm"], "AcroForm")
    result = [{"kind": "xfa_form"}] if "/XFA" in obj else []
    if "/Fields" not in obj:
        if result:
            return result
        raise ValueError("AcroForm lacks a field list")
    pending = list(reversed(array(obj["/Fields"], "AcroForm fields")))
    seen = set()
    while pending:
        node = dictionary(pending.pop(), "form field")
        if id(node) in seen:
            raise ValueError("repeated node in form field tree")
        seen.add(id(node))
        if "/Kids" in node:
            pending.extend(reversed(array(node["/Kids"], "form field children")))
        # A pure widget child is already located on its page; the parent supplies its name/value.
        if node.get("/Subtype") == "/Widget" and "/Parent" in node and "/T" not in node and "/V" not in node:
            continue
        result.append({"kind": "form_field", **field_info(node)})
    return result


def navigation_link(annotation):
    if "/A" not in annotation:
        return "/Dest" in annotation
    action = dictionary(annotation["/A"], "link action")
    kind = resolved(action.get("/S"))
    return (kind == "/URI" and bool(resolved(action.get("/URI")))
            or kind in ("/GoTo", "/GoToR") and "/D" in action)


def scan(reader, result):
    catalog = dictionary(reader.trailer["/Root"], "PDF catalog")
    findings = result["findings"]
    findings.extend(attachments(catalog))
    findings.extend(associated_files(catalog, {}))
    findings.extend(field_tree(catalog))
    result["outline_present"] = "/Outlines" in catalog
    result["link_count"] = 0
    result["pages"] = len(reader.pages)
    if not result["pages"]:
        raise ValueError("PDF contains no pages")
    for page_no, page in enumerate(reader.pages, 1):
        findings.extend(associated_files(page, {"page": page_no}))
        for index, annotation in enumerate(array(page.get("/Annots", []), "page annotations"), 1):
            obj = dictionary(annotation, "page annotation")
            subtype = str(resolved(obj.get("/Subtype", ""))).removeprefix("/")
            location = {"page": page_no, "annotation": index, "subtype": subtype}
            findings.extend(associated_files(obj, location))
            if subtype == "Link":
                result["link_count"] += 1
                if not navigation_link(obj):
                    findings.append({"kind": "other_link", **location})
            elif subtype == "FileAttachment":
                findings.append({"kind": "file_attachment", **location, "file_name": file_name(obj.get("/FS"))})
            elif subtype == "Widget":
                findings.append({"kind": "form_widget", **location, **field_info(obj)})
            else:
                kind = "review_markup" if subtype in MARKUP else "other_annotation"
                findings.append({"kind": kind, **location})
    result["counts"] = dict(Counter(item["kind"] for item in findings))


def inspect(path):
    result = {"status": "incomplete", "filename": path.name, "findings": []}
    try:
        if path.suffix.lower() != ".pdf":
            raise ValueError("select the final PDF file")
        data = path.read_bytes()
        result["sha256"] = hashlib.sha256(data).hexdigest()
        from pypdf import PdfReader
        reader = PdfReader(BytesIO(data), strict=True)
        if reader.is_encrypted:
            result["reason"] = "encrypted_pdf"
            return result
        scan(reader, result)
        if sha256(path) != result["sha256"]:
            raise ValueError("PDF changed during inspection")
        result["status"] = "needs_review" if result["findings"] else "clear"
    except ImportError as exc:
        result.update(reason="dependency_unavailable", error=str(exc))
    except Exception as exc:
        # Parser/IO errors are incomplete evidence; preserve findings already observed.
        result.update(reason="unreadable_input", error=f"{type(exc).__name__}: {exc}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("final", type=Path)
    result = inspect(parser.parse_args().final)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"clear": 0, "needs_review": 1, "incomplete": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
