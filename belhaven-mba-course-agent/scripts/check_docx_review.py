"""Inspect a final Word file for retained review markup and visible template markers."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

from fingerprint_artifact import sha256

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
STRICT_W = "http://purl.oclc.org/ooxml/wordprocessingml/main"
CONTENT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
W15 = "{http://schemas.microsoft.com/office/word/2012/wordml}"
PREFIX = "application/vnd.openxmlformats-officedocument.wordprocessingml."
PARTS = {PREFIX + kind + "+xml": root for kind, root in
         (("document.main", "document"), ("header", "hdr"), ("footer", "ftr"),
          ("footnotes", "footnotes"), ("endnotes", "endnotes"), ("comments", "comments"),
          ("settings", "settings"))}
PARTS["application/vnd.ms-word.commentsExtended+xml"] = "commentsEx"
REVISIONS = set("""
ins del moveFrom moveTo moveFromRangeStart moveFromRangeEnd moveToRangeStart moveToRangeEnd
rPrChange pPrChange sectPrChange tblPrChange tblGridChange tblPrExChange tcPrChange trPrChange
numberingChange cellIns cellDel cellMerge customXmlInsRangeStart customXmlDelRangeStart
customXmlMoveFromRangeStart customXmlMoveToRangeStart
""".split())
MARKERS = re.compile(r"\{\{[^{}\r\n]{1,80}\}\}|\[(?:insert|enter|add)\s+[^\]\r\n]{1,80}\]"
                     r"|\[(?:citation needed|待补充|待填写)\]|(?<!\w)(?:TODO|TBD)(?!\w)", re.IGNORECASE)
COMMENT_ANCHORS = {"commentReference", "commentRangeStart", "commentRangeEnd"}


def word_tag(tag):
    for ns in ("{" + W + "}", "{" + STRICT_W + "}"):
        if tag.startswith(ns):
            return tag[len(ns):]
    return ""


def word_attr(node, name):
    return node.get("{" + W + "}" + name, node.get("{" + STRICT_W + "}" + name))


def on(value):
    return value is None or value.lower() not in ("0", "false", "off")


def read_xml(package, name):
    if package.getinfo(name).file_size > 64 * 1024 * 1024:
        raise ValueError(f"{name}: XML part exceeds the 64 MiB inspection limit")
    return ET.fromstring(package.read(name))


def locate_parts(package):
    names = package.namelist()
    if len(names) != len(set(names)):
        raise ValueError("duplicate package member")
    manifest = read_xml(package, "[Content_Types].xml")
    if manifest.tag != CONTENT + "Types":
        raise ValueError("invalid content types manifest")
    kinds = {}
    for row in manifest.findall(CONTENT + "Override"):
        kind = PARTS.get(row.get("ContentType", ""))
        if kind:
            name = row.get("PartName", "").lstrip("/")
            if name in kinds:
                raise ValueError("duplicate content type declaration")
            kinds[name] = kind
    if list(kinds.values()).count("document") != 1:
        raise ValueError("expected one Word document main part")
    return kinds


def story(part, root, markers, anchors, findings):
    paragraph = 0

    def walk(node, number, fragments, removed=False):
        nonlocal paragraph
        tag = word_tag(node.tag)
        if tag == "p":
            paragraph += 1
            number, fragments = paragraph, []
        where = {"part": part, "paragraph": number}
        if tag in REVISIONS:
            findings.append({"kind": "tracked_revision", "markup": tag, **where})
        if tag in COMMENT_ANCHORS:
            ident = word_attr(node, "id")
            if ident is None:
                raise ValueError(f"{part}: comment anchor without id")
            if where not in anchors[ident]:
                anchors[ident].append(where)
        if tag in ("del", "moveFrom"):
            removed = True
        if not removed:
            if tag == "t" and fragments is not None:
                fragments.append(node.text or "")
            if tag in ("tab", "br", "cr") and fragments is not None:
                fragments.append("\n")
            if tag == "showingPlcHdr" and on(word_attr(node, "val")):
                findings.append({"kind": "placeholder", "marker": "showingPlcHdr", **where})
            if tag in ("altChunk", "subDoc"):
                findings.append({"kind": "external_content_review", "markup": tag, **where})
        for child in node:
            walk(child, number, fragments, removed)
        if tag == "p" and not removed:
            text = "".join(fragments)
            seen = {m.group() for m in MARKERS.finditer(text)}
            seen.update(m for m in markers if m in text)
            for marker in sorted(seen):
                findings.append({"kind": "placeholder", "marker": marker, **where})
    walk(root, None, None)


def inspect(path, markers=()):
    if path.suffix.lower() != ".docx":
        raise ValueError("supply the final .docx file")
    if any(not s.strip() for s in markers):
        raise ValueError("an extra marker cannot be blank")
    findings, tracking = [], []
    anchors = defaultdict(list)
    comments, states = {}, {}
    before = sha256(path)
    with ZipFile(path) as z:
        parts = locate_parts(z)
        for part, kind in parts.items():
            root = read_xml(z, part)
            if kind == "commentsEx":
                if root.tag != W15 + "commentsEx":
                    raise ValueError(f"{part}: unexpected extended comments root")
                for entry in root.iter(W15 + "commentEx"):
                    para = entry.get(W15 + "paraId")
                    if para and entry.get(W15 + "done") is not None:
                        states[para] = "marked_resolved" if on(entry.get(W15 + "done")) else "marked_open"
            elif word_tag(root.tag) != kind:
                raise ValueError(f"{part}: unexpected root for declared Word part")
            elif kind == "comments":
                for node in root:
                    if word_tag(node.tag) == "comment":
                        ident = word_attr(node, "id")
                        if ident is None or ident in comments:
                            raise ValueError(f"{part}: missing or duplicate comment id")
                        paras = [el for el in node.iter() if word_tag(el.tag) == "p"]
                        para_id = paras[-1].get(W14 + "paraId") if paras else None
                        comments[ident] = (part, para_id)
            elif kind == "settings":
                tracking.extend(on(word_attr(el, "val")) for el in root if word_tag(el.tag) == "trackRevisions")
            else:
                if kind == "document" and not any(word_tag(el.tag) == "body" for el in root):
                    raise ValueError("document body missing")
                story(part, root, markers, anchors, findings)
    for ident in sorted(comments.keys() | anchors.keys()):
        part, para = comments.get(ident, (None, None))
        findings.append({"kind": "comment", "id": ident, "part": part,
                         "resolution": states.get(para, "not_recorded"),
                         "anchor_locations": anchors.get(ident, []),
                         "comment_content_present": ident in comments})
    if sha256(path) != before:
        raise ValueError("document changed during review")
    return {"status": "needs_review" if findings else "clear", "file": path.name, "sha256": before,
            "tracking_enabled": any(tracking), "scanned_parts": sorted(parts),
            "counts": dict(Counter(r["kind"] for r in findings)), "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("final", type=Path)
    parser.add_argument("--marker", action="append", default=[], help="extra exact visible text to locate")
    args = parser.parse_args()
    try:
        result = inspect(args.final, args.marker)
    except (ValueError, OSError, BadZipFile, KeyError, RuntimeError, ET.ParseError, RecursionError) as exc:
        parser.exit(2, f"Cannot inspect final DOCX: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] != "clear")


if __name__ == "__main__":
    sys.exit(main())
