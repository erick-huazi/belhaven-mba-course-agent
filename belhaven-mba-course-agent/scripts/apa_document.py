"""Extract visible APA author-date records and citation-bearing passages from a final paper."""
from dataclasses import dataclass
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile

from check_requirement_coverage import read_body


# GROBID's bibliography annotation model separates entry boundaries from their fields.
# The local reader implements that separation for conventional APA text, without a service.
YEAR = r"(?:[12]\d{3}[a-z]?|n\.\s*d\.(?:-[a-z])?)"
DATE = re.compile(r"\(\s*(" + YEAR + r")(?:,\s*[^()\n]+)?\s*\)", re.I)
HEADINGS = {"references", "reference list", "bibliography", "参考文献", "參考文獻"}
SUPPLEMENT = re.compile(r"(?:appendi(?:x|ces)(?:\s+[A-Z0-9])?(?:\s*[:.–—-]\s*.+)?|"
                        r"supplement(?:al|ary)? (?:materials?|information)|附录(?:\s*[A-Z0-9一二三])?)", re.I)
LETTER = r"[^\W\d_]"
SURNAME = rf"{LETTER}+(?:[-'’‐‑. ]{LETTER}+)*"
INITIALS = rf"(?:{LETTER}\.\s*(?:[-‐‑]\s*)?)+"
PERSON = re.compile(rf"({SURNAME}),\s*({INITIALS})(?:,\s*(?:Jr\.|Sr\.|III|II|IV))?")
ORG = re.compile(r"\b(?:university|college|institute|institution|bank|foundation|council|committee|"
                 r"commission|department|agency|office|board|organization|organisation|association|"
                 r"bureau|laboratory|group|society|centers?|centres?|press|ministry|corporation|"
                 r"company|inc\.?|ltd\.?|alliance|authority|fund|nations|analytics|partners|labs?|"
                 r"secretariat|task force|administration)\b", re.I)


@dataclass(frozen=True)
class Line:
    text: str
    location: str


def location(lines):
    first = lines[0].location
    return first if len(lines) == 1 else f"{first} – {lines[-1].location}"


def issue(code, where, detail):
    return {"code": code, "location": where, "detail": detail}


def heading(line):
    # Only an entire heading can mark a boundary. A sentence mentioning references cannot.
    value = re.sub(r"^#{1,6}\s+|\s+#+$", "", line.strip())
    return value.strip("*_ \t").rstrip(":：").strip().casefold()


def person_names(prefix):
    names = []
    pos = 0
    while pos < len(prefix):
        match = PERSON.match(prefix, pos)
        if not match:
            return []
        names.append(match[1].strip())
        pos = match.end()
        if pos == len(prefix):
            break
        between = re.match(r"\s*,\s*(?:&\s*)?|\s*&\s*", prefix[pos:])
        if not between:
            return []
        pos += between.end()
    return names


def organization_label(name):
    return bool(ORG.search(name) or name.isupper() or
                (name.isalpha() and any(ch.isupper() for ch in name[1:])))


def split_entry(lines, issues):
    text = " ".join(line.text.strip() for line in lines)
    where = location(lines)
    match = DATE.search(text)
    if not match:
        issues.append(issue("unparsed_reference", where, text))
        return None
    prefix = text[:match.start()].strip()
    names = person_names(prefix)
    if not names:
        literal = prefix.removesuffix(".").strip()
        if not literal or len(literal) > 200 or PERSON.match(prefix) or not organization_label(literal):
            # No-author works begin with titles; assigning those titles to an invented person/org
            # would distort both citation matching and suggestions for missing years.
            issues.append(issue("author_needs_review", where, text))
            return None
        names = [literal]
    if not text[match.end():].strip(" ."):
        issues.append(issue("reference_details_missing", where, text))
    year = re.sub(r"\s+", "", match[1].lower())
    return {"authors": names, "year": year, "text": text, "location": where}


def starts_entry(text, next_text):
    if PERSON.match(text):
        return True
    if text.endswith(",") and re.fullmatch(SURNAME, text[:-1]) and re.match(INITIALS, next_text):
        return True
    date = DATE.search(text)
    if date and date.start() > 0:
        # An entry beginning with a standalone name/title is allowed to reach split_entry
        # even when its author requires manual review.
        return text[:date.start()].rstrip().endswith(".")
    first, divider, _ = text.partition(". ")
    # A publisher on its own wrapped line ("University Press.") can belong to
    # the preceding work. A new author standing alone is normally followed by its date.
    return bool(organization_label(first) and (divider or DATE.match(next_text)))


def references_from(lines, issues):
    result = []
    entry = []
    previous_blank = False

    def finish():
        if entry:
            parsed = split_entry(entry, issues)
            if parsed:
                result.append(parsed)
            entry.clear()

    for index, row in enumerate(lines):
        txt = row.text
        if not txt.strip():
            previous_blank = True
            continue
        # Continuation of a wrapped author list or a date on the following extracted line.
        continued = entry and not any(DATE.search(part.text) for part in entry) and (
            entry[-1].text.rstrip().endswith((",", "&")) or txt.startswith(("&", "(")))
        next_text = lines[index + 1].text if index + 1 < len(lines) else ""
        if entry and not continued and (starts_entry(txt, next_text) or previous_blank):
            finish()
        entry.append(row)
        previous_blank = False
    finish()
    return result


def citation_passages(lines):
    result = []
    pending = []
    for line in lines:
        if not line.text:
            continue
        # Merge when a citation crosses a physical line. Keep the complete location range.
        text = " ".join(p.text for p in pending)
        if pending and text.count("(") <= text.count(")") and not DATE.match(line.text):
            result.append({"text": text, "location": location(pending)})
            pending = []
        pending.append(line)
    if pending:
        result.append({"text": " ".join(p.text for p in pending), "location": location(pending)})
    return result


def document_lines(path, issues):
    pages, engine = read_body(path)
    pdf = path.suffix.lower() == ".pdf"
    word = path.suffix.lower() == ".docx"
    if not pages:
        issues.append(issue("unreadable_text", "document", "No pages could be extracted."))
    if word:
        with ZipFile(path) as doc:
            extra_parts = set(doc.namelist()) & {"word/footnotes.xml", "word/endnotes.xml"}
            if extra_parts:
                issues.append(issue("check_note_parts", "document", ", ".join(sorted(extra_parts))))
    lines = []
    for number, page in enumerate(pages, 1):
        label = f"page {number}" if pdf else "document"
        if page.images or not page.text.strip():
            issues.append(issue("visual_review", label, "Check images, hidden or unavailable text in the original."))
        physical_lines = page.text.splitlines()
        for i, text in enumerate(physical_lines, 1):
            text = text.strip()
            if pdf and text.isdigit() and i in (1, len(physical_lines)):
                continue
            where = f"page {number}, line {i}" if pdf else f"{'paragraph' if word else 'line'} {i}"
            lines.append(Line(text, where))
    return lines, engine


def extract(path: Path):
    path = Path(path)
    issues = []
    try:
        lines, reader = document_lines(path, issues)
    except (BadZipFile, UnicodeError) as error:
        raise ValueError(f"Cannot read paper: {error}") from error
    headings = [i for i, line in enumerate(lines) if heading(line.text) in HEADINGS]
    if not headings:
        issues.append(issue("reference_heading_missing", "document", "Expected a separate References heading."))
        return {"body": citation_passages(lines), "references": [], "issues": issues, "reader": reader}
    start = headings[-1]
    if len(headings) != 1:
        # A contents page may repeat the title. Conversely some PDFs repeat the
        # reference heading at the top of every bibliography page. Keep usable entries.
        for index in headings:
            near = [line.text for line in lines[index + 1:index + 6] if line.text]
            if near and starts_entry(near[0], near[1] if len(near) > 1 else ""):
                start = index
                break
        issues.append(issue("multiple_reference_headings", lines[start].location,
                            "Verify these section boundaries: " + ", ".join(lines[i].location for i in headings)))
    end = next((i for i in range(start + 1, len(lines)) if SUPPLEMENT.fullmatch(heading(lines[i].text))), len(lines))
    section = [line for line in lines[start + 1:end] if heading(line.text) not in HEADINGS]
    refs = references_from(section, issues)
    if not refs:
        issues.append(issue("no_parsed_references", lines[start].location, "Review the reference section."))
    body = citation_passages(lines[:start])
    if end < len(lines):
        body.extend(citation_passages(lines[end+1:]))
        issues.append(issue("supplement_after_references", lines[end].location,
                            "Supplement text was scanned separately. Verify its citation scope."))
    return {"body": body, "references": refs, "issues": issues, "reader": reader}
