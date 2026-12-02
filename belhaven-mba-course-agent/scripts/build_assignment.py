"""Build an editable bilingual Word assignment from the supplied, verified content."""
import argparse
import json
import math
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from fingerprint_artifact import sha256
from render_course_pdf import publish_new
from review_final import fields
from verify_citations import read_json


W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
WORD_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml."
ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
IDENTITY = ("student", "course", "instructor", "date")
TEXT_LABELS = {
    "en": ("en-US", "References", "AI disclosure"),
    "zh": ("zh-CN", "参考文献", "AI 使用说明"),
}


def clean_text(value, field, *, allow_blank=False):
    if not isinstance(value, str) or (not allow_blank and not value.strip()):
        raise ValueError(f"{field} requires a nonblank string")
    if ILLEGAL_XML.search(value):
        raise ValueError(f"{field} contains an unsupported XML character")
    return value.replace("\r\n", "\n").replace("\r", "\n")


def array(value, field):
    if not isinstance(value, list):
        raise ValueError(f"{field} requires an array")
    return value


def paragraph(value, style="Normal"):
    chunks = re.split(r"([\n\t])", value)
    runs = []
    for chunk in chunks:
        if chunk == "\n":
            runs.append("<w:br/>")
        elif chunk == "\t":
            runs.append("<w:tab/>")
        elif chunk:
            runs.append(f'<w:t xml:space="preserve">{escape(chunk)}</w:t>')
    return f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr><w:r>{"".join(runs)}</w:r></w:p>'


def word_table(table):
    fields(table, ("headers", "rows", "caption"), ("headers", "rows"))
    headers = [clean_text(v, "column heading") for v in array(table["headers"], "headers")]
    rows = array(table["rows"], "rows")
    if not 1 <= len(headers) <= 63 or not rows:
        raise ValueError("a Word table needs 1 to 63 columns and at least one data row")
    width = 9360 // len(headers)
    parts = []
    if "caption" in table:
        parts.append(paragraph(clean_text(table["caption"], "caption"), "TableCaption"))
    parts.append('<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/><w:tblBorders>')
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        parts.append(f'<w:{edge} w:val="single" w:sz="4" w:color="999999"/>')
    parts.append("</w:tblBorders></w:tblPr><w:tblGrid>")
    parts.extend(f'<w:gridCol w:w="{width}"/>' for _ in headers)
    parts.append("</w:tblGrid>")
    for index, row in enumerate([headers, *rows]):
        if not isinstance(row, list) or len(row) != len(headers):
            raise ValueError(f"table row {index} must have {len(headers)} cells")
        parts.append("<w:tr>")
        if index == 0:
            parts.append("<w:trPr><w:tblHeader/></w:trPr>")
        for value in row:
            if type(value) is int or (type(value) is float and math.isfinite(value)):
                value = str(value)
            content = clean_text(value, "table cell", allow_blank=True)
            parts.append(f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>')
            parts.append(paragraph(content, "TableHeading" if index == 0 else "TableText"))
            parts.append("</w:tc>")
        parts.append("</w:tr>")
    parts.append("</w:tbl>")
    return "".join(parts)


def document(spec):
    allowed = ("title", *IDENTITY, "lang", "sections", "references", "ai_disclosure", "line_spacing")
    fields(spec, allowed, ("title", "sections"))
    language = spec.get("lang", "en")
    if not isinstance(language, str) or language not in TEXT_LABELS:
        raise ValueError("lang must be en or zh")
    spacing = spec.get("line_spacing", 1.5)
    if type(spacing) not in (float, int) or spacing not in (1, 1.5, 2):
        raise ValueError("line_spacing must be 1, 1.5 or 2")
    locale, ref_label, disclosure_label = TEXT_LABELS[language]
    parts = [paragraph(clean_text(spec["title"], "title"), "Title")]
    for key in IDENTITY:
        if key in spec:
            parts.append(paragraph(clean_text(spec[key], key), "Identity"))
    sections = array(spec["sections"], "sections")
    if not sections:
        raise ValueError("sections needs at least one answer")
    for section in sections:
        fields(section, ("heading", "paragraphs", "tables"), ("heading",))
        texts = array(section.get("paragraphs", []), "paragraphs")
        tables = array(section.get("tables", []), "tables")
        if not texts and not tables:
            raise ValueError("each section needs paragraphs or a table")
        parts.append(paragraph(clean_text(section["heading"], "heading"), "Heading1"))
        parts.extend(paragraph(clean_text(v, "paragraph")) for v in texts)
        parts.extend(word_table(table) for table in tables)
    if "ai_disclosure" in spec:
        parts.append(paragraph(disclosure_label, "Heading1"))
        parts.append(paragraph(clean_text(spec["ai_disclosure"], "ai_disclosure")))
    refs = array(spec.get("references", []), "references")
    if refs:
        parts.append(paragraph(ref_label, "Heading1"))
        parts.extend(paragraph(clean_text(v, "reference"), "Reference") for v in refs)
    section_layout = ('<w:sectPr><w:pgSz w:w="12240" w:h="15840"/>'
                      '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" '
                      'w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>')
    xml = f'<w:document xmlns:w="{W}"><w:body>{"".join(parts)}{section_layout}</w:body></w:document>'
    return xml, locale, int(240 * spacing)


def styles(locale, line_height):
    def style(name, label, properties="", run=""):
        return (f'<w:style w:type="paragraph" w:styleId="{name}"><w:name w:val="{label}"/>'
                f'<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr>{properties}</w:pPr>'
                f'<w:rPr>{run}</w:rPr></w:style>')
    keep = "<w:keepNext/><w:keepLines/>"
    table_spacing = '<w:spacing w:before="20" w:after="20" w:line="240" w:lineRule="auto"/>'
    result = [
        f'<w:styles xmlns:w="{W}"><w:docDefaults><w:rPrDefault><w:rPr>'
        '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="SimSun"/>'
        f'<w:sz w:val="24"/><w:szCs w:val="24"/><w:lang w:val="{locale}" w:eastAsia="zh-CN"/>'
        '</w:rPr></w:rPrDefault><w:pPrDefault/></w:docDefaults>',
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
        f'<w:pPr><w:widowControl/><w:wordWrap w:val="0"/><w:spacing w:after="80" w:line="{line_height}" w:lineRule="auto"/></w:pPr></w:style>',
        style("Title", "Title", keep + '<w:spacing w:after="120"/><w:jc w:val="center"/>',
              '<w:b/><w:sz w:val="32"/>'),
        style("Heading1", "heading 1", keep + '<w:spacing w:before="140" w:after="60"/><w:outlineLvl w:val="0"/>',
              '<w:b/><w:sz w:val="26"/>'),
        style("Identity", "Assignment details", '<w:spacing w:after="20"/><w:jc w:val="center"/>'),
        style("Reference", "Reference entry", '<w:ind w:left="720" w:hanging="720"/>'),
        style("TableCaption", "Table caption", keep + '<w:spacing w:after="40"/>', "<w:i/>"),
        style("TableHeading", "Table heading", table_spacing, "<w:b/>"),
        style("TableText", "Table text", table_spacing),
        "</w:styles>"]
    return "".join(result)


def write_package(path, body, locale, line_height):
    types = (f'<Types xmlns="{TYPES}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             f'<Override PartName="/word/document.xml" ContentType="{WORD_TYPE}document.main+xml"/>'
             f'<Override PartName="/word/styles.xml" ContentType="{WORD_TYPE}styles+xml"/></Types>')
    with ZipFile(path, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", types)
        archive.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE}"><Relationship Id="doc" '
                        f'Type="{REL}officeDocument" Target="word/document.xml"/></Relationships>')
        archive.writestr("word/document.xml", body)
        archive.writestr("word/styles.xml", styles(locale, line_height))
        archive.writestr("word/_rels/document.xml.rels", f'<Relationships xmlns="{PACKAGE}"><Relationship Id="styles" '
                        f'Type="{REL}styles" Target="styles.xml"/></Relationships>')


def build(source, destination):
    source, destination = Path(source), Path(destination)
    if destination.suffix.lower() != ".docx":
        raise ValueError("output must be a .docx")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"choose a new document path: {destination}")
    before = sha256(source)
    spec = read_json(source)
    body, locale, line_height = document(spec)
    with TemporaryDirectory() as temp:
        staged = Path(temp) / "assignment.docx"
        write_package(staged, body, locale, line_height)
        fingerprint = sha256(staged)
        if sha256(source) != before:
            raise ValueError("assignment input changed during the build; retry with the saved version")
        publish_new(staged, destination)
    return {"status": "created", "source": source.name, "source_sha256": before,
            "file": destination.name, "sha256": fingerprint, "sections": len(spec["sections"])}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="UTF-8 JSON with title and answer sections")
    cli.add_argument("destination", type=Path, help="a new .docx output")
    args = cli.parse_args()
    try:
        result = build(args.source, args.destination)
    except (OSError, ValueError, RecursionError) as exc:
        cli.exit(2, f"Cannot build assignment: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
