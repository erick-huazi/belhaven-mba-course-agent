"""Check printed APA reference entries against a separately supplied CSL-JSON library."""
import re
import unicodedata
from html import unescape

from compare_reference_metadata import doi, names, normalized, year
from verify_citations import read_json

DOI = re.compile(r"\b10\.\d{4,9}/[^\s<>\"“”]+", re.I)
DATE = re.compile(r"\((?:\d{4}[a-z]?|n\.d\.(?:-[a-z])?)(?:,\s*[^()]*)?\)\s*\.", re.I)


def fold(text):
    value = unicodedata.normalize("NFKC", text)
    return normalized(value.translate(str.maketrans({"’": "'", "‘": "'", "–": "-", "—": "-", "‐": "-"})))


def families(item):
    result = []
    for name in names(item):
        if not isinstance(name, dict):
            return []
        label = name.get("literal") or " ".join(str(name[key]) for key in ("non-dropping-particle", "family")
                                              if name.get(key))
        if not label:
            return []
        result.append(fold(label))
    return result


def load_catalog(path):
    data = read_json(path)
    records = data if isinstance(data, list) else [data]
    indexed = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("catalog must contain CSL-JSON objects")
        value = record.get("id")
        if value is None or value == "":
            identifier = doi(record.get("DOI"))
            if DOI.fullmatch(identifier):
                value = identifier
        if isinstance(value, bool) or not isinstance(value, (str, int)) or not str(value).strip():
            raise ValueError("each catalog record needs an id or a full DOI")
        key = str(value)
        if key in indexed:
            raise ValueError(f"duplicate catalog id: {key}")
        indexed[key] = record
    if not indexed:
        raise ValueError("empty CSL-JSON catalog")
    return indexed


def title_at_start(entry_tail, title):
    if not isinstance(title, str):
        return False
    title = fold(unescape(re.sub(r"</?(?:i|b|em|strong|sup|sub|span)(?: [^<>]*)?>", "", title, flags=re.I)))
    if not title or not entry_tail.startswith(title):
        return False
    rest = entry_tail[len(title):]
    if not rest:
        return True
    # Accept an ending or edition marker, not a longer word or subtitle.
    return (rest.startswith((". ", " (", " [")) or rest == "."
            or (title[-1] in "?!" and rest.startswith(" ")))


def doi_spellings(raw):
    token = doi(raw)
    yield token
    # Include the literal identifier before considering trailing sentence punctuation.
    clean = token.rstrip(".,;")
    while clean.endswith(")") and clean.count(")") > clean.count("("):
        clean = clean[:-1]
    if clean != token:
        yield clean


EDITION = re.compile(r"\((\d+)(?:st|nd|rd|th)?\s+ed\.?\)", re.I)


def edition_number(value):
    match = re.fullmatch(r"(\d+)(?:st|nd|rd|th)?(?:\s+ed\.?)?", normalized(value))
    return int(match[1]) if match else None


def inspect(reference, catalog):
    entry = reference["text"]
    date_marker = DATE.search(entry)
    tail = fold(entry[date_marker.end():]) if date_marker else ""
    identifiers = [m.group() for m in DOI.finditer(entry)]
    printed_dois = {d for raw in identifiers for d in doi_spellings(raw)}
    by_doi = {key for key, item in catalog.items() if doi(item.get("DOI")) in printed_dois}
    by_title = {key for key, item in catalog.items() if title_at_start(tail, item.get("title"))}
    candidates = by_title | by_doi
    result = {"location": reference["location"], "entry": entry, "candidates": sorted(candidates)}
    if by_doi and by_title and not (by_doi & by_title):
        return {**result, "status": "field_conflict", "issues": ["title_and_doi_identify_different_records"]}
    if by_doi and by_title:
        candidates = by_doi & by_title
    edition = EDITION.search(tail)
    printed_edition = int(edition[1]) if edition else None
    if len(candidates) > 1 and printed_edition is not None:
        same_edition = {k for k in candidates if edition_number(catalog[k].get("edition")) == printed_edition}
        if len(same_edition) == 1 and all(edition_number(catalog[k].get("edition")) is not None for k in candidates):
            candidates = same_edition
    if len(candidates) != 1:
        return {**result, "status": "ambiguous" if candidates else "unresolved",
                "issues": ["multiple_possible_records" if candidates else "no_matching_title_or_doi"]}
    key = next(iter(candidates))
    item = catalog[key]
    issues = []
    if not by_title:
        issues.append("title_not_confirmed")
    expected_doi = doi(item.get("DOI"))
    if identifiers and (expected_doi not in printed_dois or len(set(identifiers)) > 1):
        issues.append("doi_difference_or_extra_identifier")
    elif expected_doi and not identifiers:
        issues.append("catalog_doi_not_printed")
    author_names = families(item)
    if not author_names:
        issues.append("catalog_author_unknown")
    elif [fold(s) for s in reference["authors"]] != author_names:
        issues.append("author_sequence_differs")
    source_year = year(item)
    if not source_year:
        issues.append("catalog_year_unknown")
    elif re.sub(r"(?<=\d)[a-z]$", "", reference["year"].lower()) != source_year:
        issues.append("year_differs")
    catalog_edition = edition_number(item.get("edition"))
    if printed_edition is not None and printed_edition != catalog_edition:
        issues.append("edition_differs" if catalog_edition is not None else "catalog_edition_unknown")
    elif printed_edition is None and item.get("edition") and catalog_edition != 1:
        issues.append("verify_edition_in_entry")
    return {**result, "record_id": key, "status": "check_fields" if issues else "checked_fields_agree",
            "issues": issues, "catalog_fields": {"title": item.get("title"), "author": author_names,
                                                  "year": source_year, "DOI": expected_doi, "edition": item.get("edition")}}


def reconcile(references, path):
    catalog = load_catalog(path)
    rows = [inspect(ref, catalog) for ref in references]
    complete = bool(rows) and all(r["status"] == "checked_fields_agree" for r in rows)
    return {"status": "checked_fields_agree" if complete else "needs_review", "rows": rows,
            "scope": "Visible titles, printed family or organization names, years, numeric editions and supplied DOIs. "
                     "The supplied catalog's provenance, source existence and citation meaning require separate evidence."}
