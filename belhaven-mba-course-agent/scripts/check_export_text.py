"""Compare the ordered text of a reviewed DOCX body with a final PDF text layer."""
import argparse
from dataclasses import dataclass, field
from difflib import SequenceMatcher
import json
from pathlib import Path
import posixpath
import re
import sys
import unicodedata
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from check_requirement_coverage import docx_body
from check_page_limit import read_pdf
from fingerprint_artifact import sha256

# Han characters can wrap across a line without an inter-word separator.
HAN = "\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af"
TOKENS = re.compile(f"[{HAN}]|[^\\W{HAN}]+|[^\\s\\w]", re.UNICODE)
MAX_SHOWN = 30


def tokens(text):
    return TOKENS.findall(unicodedata.normalize("NFC", text))


def tag(node):
    return node.tag.rsplit("}", 1)[-1]


def attr(node, name):
    return next((value for key, value in node.attrib.items() if key.rsplit("}", 1)[-1] == name), "")


@dataclass
class TextStream:
    words: list = field(default_factory=list)
    locations: list = field(default_factory=list)

    def add(self, text, where):
        words = tokens(text)
        self.words.extend(words)
        self.locations.extend([where] * len(words))

    def snippet(self, start, end):
        if start == end:
            return {"after": self.locations[start - 1] if start else None,
                    "before": self.locations[start] if start < len(self.words) else None}
        return {"from": self.locations[start], "to": self.locations[end - 1],
                "token_count": end - start, "tokens": self.words[start:min(end, start + MAX_SHOWN)]}


@dataclass
class Margins:
    fixed: dict = field(default_factory=lambda: {"header": set(), "footer": set()})
    page_fields: set = field(default_factory=set)
    numeric_body_lines: set = field(default_factory=set)


def bare_page_number(root):
    """One PAGE field, without labels, extra fields, or other visible content."""
    paragraphs = list(root.findall(".//{*}p"))
    if len(paragraphs) != 1:
        return False
    simple = list(root.findall(".//{*}fldSimple"))
    if simple:
        if len(simple) != 1 or attr(simple[0], "instr").strip().upper() != "PAGE":
            return False
        inside = set(simple[0].iter())
        return all(tag(n) not in {"fldChar", "instrText"} and
                   (tag(n) != "t" or n in inside or not (n.text or "").strip()) for n in root.iter())
    events, command = [], []
    for node in root.iter():
        name = tag(node)
        if name == "fldChar":
            events.append(attr(node, "fldCharType"))
        elif name == "instrText":
            if events != ["begin"]:
                return False
            command.append(node.text or "")
        elif name == "t" and (node.text or "").strip() and events != ["begin", "separate"]:
            return False
    return events in (["begin", "separate", "end"], ["begin", "end"]) and "".join(command).strip().upper() == "PAGE"


def word_context(path):
    """Identify simple edge paragraphs from actual header/footer references, never guessed repeats."""
    margins = Margins()
    reasons = set()
    with ZipFile(path) as package:
        main = ET.fromstring(package.read("word/document.xml"))
        normal_page_numbers = (len(main.findall(".//{*}sectPr")) == 1 and
                               main.find(".//{*}pgNumType") is None)
        rel_path = "word/_rels/document.xml.rels"
        relations = {}
        if rel_path in package.namelist():
            for rel in ET.fromstring(package.read(rel_path)):
                if rel.get("TargetMode") != "External":
                    relations[rel.get("Id")] = rel.get("Target", "")
        for node in main.iter():
            name = tag(node)
            if name in {"fldChar", "fldSimple", "footnoteReference", "endnoteReference", "ins", "del",
                        "moveFrom", "moveTo", "vMerge", "hMerge", "numPr", "sdt", "instrText"}:
                reasons.add("generated, marked-up, or complex Word body")
            if name == "gridSpan" and attr(node, "val") != "1":
                reasons.add("merged Word table")
            if name == "cols" and (attr(node, "num") not in ("", "1") or len(node.findall("{*}col")) > 1):
                reasons.add("multi-column Word layout")
            if name not in ("headerReference", "footerReference"):
                continue
            side = name.removesuffix("Reference")
            target = relations.get(attr(node, "id"), "")
            part = posixpath.normpath(posixpath.join("word", target)).lstrip("/")
            if not target or part not in package.namelist():
                reasons.add("unresolved Word running " + side)
                continue
            root = ET.fromstring(package.read(part))
            names = {tag(n) for n in root.iter()}
            if names & {"drawing", "pict", "tab", "br", "cr", "tbl",
                        "vanish", "specVanish", "webHidden", "ins", "del", "AlternateContent", "sdt",
                        "sym", "object", "noBreakHyphen", "softHyphen", "numPr", "altChunk"}:
                reasons.add("complex Word running " + side)
                continue
            if names & {"fldChar", "fldSimple", "instrText"}:
                if normal_page_numbers and bare_page_number(root):
                    margins.page_fields.add(side)
                else:
                    reasons.add("complex Word running " + side)
                continue
            paragraphs = [
                " ".join("".join(t.text or "" for t in par.iter() if tag(t) == "t").split())
                for par in root.iter() if tag(par) == "p"]
            nonempty = [line for line in paragraphs if line]
            if len(nonempty) > 1:
                reasons.add("multiline Word running " + side)
            elif nonempty:
                margins.fixed[side].add(nonempty[0])
    return margins, reasons


def source_text(path):
    content, _ = docx_body(path)
    margins, reasons = word_context(path)
    stream = TextStream()
    if content[0].images:
        reasons.add("visual or hidden Word content")
    body_lines = set()
    for index, line in enumerate(content[0].text.splitlines(), 1):
        stream.add(line, index)
        body_lines.add(" ".join(line.split()))
    for side, strings in margins.fixed.items():
        ambiguous = strings & body_lines
        if ambiguous:
            reasons.add("Word body repeats a running " + side)
            strings.difference_update(ambiguous)
    margins.numeric_body_lines = {line for line in body_lines if line.isdecimal()}
    if not stream.words:
        reasons.add("empty Word text layer")
    return stream, margins, reasons


def pdf_text(pages, margins):
    stream = TextStream()
    uncertain, excluded, margin_ambiguities = [], [], []
    for page, record in enumerate(pages, 1):
        lines = [" ".join(line.split()) for line in record.text.splitlines() if line.strip()]
        for side, idx in (("header", 0), ("footer", -1)):
            if not lines:
                continue
            is_page_number = side in margins.page_fields and lines[idx] == str(page)
            if is_page_number and lines[idx] in margins.numeric_body_lines:
                margin_ambiguities.append(page)
            elif lines[idx] in margins.fixed[side] or is_page_number:
                excluded.append({"page": page, "kind": side, "text": lines.pop(idx)})
        if record.images or not lines or "\ufffd" in record.text or "\x00" in record.text:
            uncertain.append(page)
        for line in lines:
            stream.add(line, page)
    return stream, uncertain, excluded, sorted(set(margin_ambiguities))


def edits(left, right):
    # Anchor the shared edges first so a deleted paragraph's trailing punctuation
    # cannot displace the identical punctuation at the end of the preceding one.
    start = 0
    while start < min(len(left), len(right)) and left[start] == right[start]:
        start += 1
    a, b = len(left), len(right)
    while a > start and b > start and left[a - 1] == right[b - 1]:
        a, b = a - 1, b - 1
    matcher = SequenceMatcher(None, left[start:a], right[start:b])
    for op, i, j, k, l in matcher.get_opcodes():
        if op != "equal":
            yield op, i + start, j + start, k + start, l + start


def compare(source, final):
    if source.suffix.lower() != ".docx" or final.suffix.lower() != ".pdf":
        raise ValueError("supply the reviewed Word .docx followed by the exported .pdf")
    with final.open("rb") as f:
        if b"%PDF-" not in f.read(1024):
            raise ValueError("final file lacks a PDF header")
    before, after = sha256(source), sha256(final)
    left, margins, reasons = source_text(source)
    pages = []
    errors = {}
    reader = None
    for engine in ("pypdf", "pdfplumber"):
        try:
            _, pages = read_pdf(final, engine, count_only=False)
            reader = engine
            break
        except Exception as exc:
            errors[engine] = type(exc).__name__
    if not pages:
        reasons.add("no readable PDF pages")
    right, uncertain, excluded, margin_ambiguities = pdf_text(pages, margins)
    if margin_ambiguities:
        reasons.add("PDF page edge may be either a PAGE field or a numeric body line")
    if uncertain:
        reasons.add("incomplete or unreliable PDF text layer")
    differences, count = [], 0
    if left.words != right.words:
        for action, a, b, c, d in edits(left.words, right.words):
            count += 1
            if len(differences) < MAX_SHOWN:
                differences.append({"operation": action, "source_paragraphs": left.snippet(a, b),
                                    "pdf_physical_pages": right.snippet(c, d)})
    if sha256(source) != before or sha256(final) != after:
        raise ValueError("source or final file changed during comparison")
    status = "needs_visual_review" if reasons else ("differences" if count else "text_matches")
    return {"status": status, "source_sha256": before, "pdf_sha256": after, "source": source.name,
            "final": final.name, "pdf_reader": reader, "reader_errors": errors, "physical_pages": len(pages),
            "source_token_count": len(left.words), "pdf_token_count": len(right.words),
            "visual_review_reasons": sorted(reasons), "uncertain_pdf_pages": uncertain,
            "excluded_running_lines": excluded, "ambiguous_page_numbers": margin_ambiguities,
            "difference_count": count, "differences": differences,
            "visual_layout": "not_assessed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("final", type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.source, args.final)
    except (ValueError, OSError, KeyError, BadZipFile, ET.ParseError, RecursionError) as exc:
        parser.exit(2, f"Cannot compare export: {exc}\n")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return int(result["status"] != "text_matches")


if __name__ == "__main__":
    sys.exit(main())
