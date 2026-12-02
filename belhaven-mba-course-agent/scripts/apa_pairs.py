"""Match visible English APA author/date citations to already extracted reference records."""
from collections import defaultdict
import re
import unicodedata


YEAR = r"(?:(?:1[0-9]{3}|20[0-9]{2})[a-z]?|n\.\s*d\.(?:-[a-z])?|in press)"
YEAR_RE = re.compile(r"(?<!\w)" + YEAR + r"(?!\w)", re.I)
MONTH = (r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
         r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)\.?)")
MONTH_YEAR = MONTH + r"\s+(?:1[0-9]{3}|20[0-9]{2})"
MONTH_RANGE = re.compile(MONTH_YEAR + r"(?:\s+(?:through|to)\s+|\s*[-–—]\s*)" + MONTH_YEAR, re.I)
ALIAS = r"[A-Z][A-Z0-9-]{1,14}"
LOCATOR = re.compile(r"^(?:pp?\.|paras?\.|chap(?:ter)?\.?|sections?|tables?|fig(?:ure)?\.?)\s*\S|^§", re.I)
PERSONAL = re.compile(r"(?:^|,\s*)personal communication\s*,", re.I)
SECONDARY = re.compile(r",?\s*\bas cited in\s+", re.I)
INSTITUTION = {"administration", "agency", "association", "authority", "bank", "board", "bureau", "center",
               "centre", "commission", "committee", "council", "department", "foundation", "fund", "institute",
               "ministry", "office", "organisation", "organization", "university"}
QUALIFIER = re.compile(r"^(?:(?:see(?: also)?|e\.g\.,?|cf\.|for example,?)\s+)", re.I)
ETAL = re.compile(r"[, ]+\bet\s+al\.?$", re.I)
CONNECTORS = {"de", "del", "da", "di", "der", "du", "van", "von", "la", "le", "of", "for", "the", "and", "&"}
TOKEN = re.compile(r"[^\W\d_]+(?:[-'’‐‑][^\W\d_]+)*\.?|&", re.UNICODE)
PARENS = re.compile(r"\(([^()]*)\)")
INITIALS = r"(?:[^\W\d_]\.\s*(?:-\s*)?)+"


def norm(value):
    value = unicodedata.normalize("NFC", value).replace("’", "'").replace("‐", "-").replace("‑", "-")
    return " ".join(value.casefold().split())


def year_key(value):
    return norm(value).replace("n. d.", "n.d.")


def group_key(value):
    # A reference parser can consume the sentence-final point after a legal suffix.
    # Do not fold points inside abbreviations, or strip other punctuation and initials.
    return re.sub(r"\b(inc|ltd|corp|co|plc)\.$", r"\1", norm(value))


def narrative_name(prefix, group_names):
    """Collect a name immediately before a year; stop at punctuation or ordinary prose."""
    prefix = prefix[-400:].rstrip()
    # Full group author names can contain periods, commas or a leading article.
    for group_name in group_names:
        if re.search(r"(?<!\w)" + re.escape(group_name) + "$", prefix, re.I):
            return prefix[-len(group_name):]
    end = len(prefix)
    kept = []
    for token in reversed(list(TOKEN.finditer(prefix))):
        gap = prefix[token.end():end]
        if gap.strip(" \t\r\n,") or ("\n\n" in gap):
            break
        word = token.group()
        if word.casefold() in {"et", "al."} or word in CONNECTORS or word[0].isupper():
            kept.append(word)
            end = token.start()
        else:
            break
    if not kept:
        return ""
    name = prefix[end:].strip()
    # Sentence introductions can border a name ("According to Cooper", "As Ng").
    name = re.sub(r"^(?:(?:As|See|The|Both|Following|Unlike|In|While|However,|Also,|Moreover,|Similarly,)\s+)+", "", name)
    name = re.sub(r"^(?:(?:and|of|for|the|&)\s+)+", "", name)
    return name


def authors_for(raw, keys, aliases):
    """Match full ordered authors or the explicit leading names of an et al. citation."""
    label = norm(raw)
    abr = aliases.get(label, set())
    labels = abr or {label}
    exact = [i for i, authors in enumerate(keys) if len(authors) == 1 and authors[0] in labels]
    if exact or abr:
        return exact
    head = ETAL.sub("", raw)
    shortened = head != raw
    # Keep named coauthors in the comparison, including expanded disambiguating names.
    names = [norm(name) for name in re.split(r"\s*,?\s+(?:and|&)\s+|\s*,\s*|\s*&\s*", head, flags=re.I) if name]
    if shortened:
        return [i for i, authors in enumerate(keys)
                if len(authors) >= 3 and len(authors) > len(names) and authors[:len(names)] == names]
    return [i for i, authors in enumerate(keys) if authors == names]


def looks_like_name(label):
    words = label.replace(",", " ").split()
    return (bool(words) and any(word[0].isupper() for word in words)
            and len(words) <= 20 and all(re.fullmatch(r"[\w.'’‐‑&-]+", word) for word in words))


def group_words(name):
    return [word for word in re.findall(r"[^\W\d_]+", norm(name)) if word not in CONNECTORS]


def possible_groups(label, groups):
    """Suggest institutional candidates; similar initials or prefixes cannot establish identity."""
    prefix = group_words(label)
    acronym = re.fullmatch(ALIAS, label)
    suggestions = []
    for i, name in groups.items():
        words = group_words(name)
        if acronym:
            initials = "".join(w[0] for w in words)
            if initials.endswith(label.lower()) and len(label) >= 2:
                suggestions.append(i)
        elif len(prefix) >= 2 and len(prefix) < len(words) and words[:len(prefix)] == prefix:
            suggestions.append(i)
    return suggestions


def reference_initials(entry):
    source = re.match(re.escape(entry["authors"][0]) + r"\s*,\s*(" + INITIALS + ")",
                      entry["text"].lstrip(), re.I)
    if source:
        return "".join(c for c in norm(source[1]) if c.isalpha())
    return ""


def date_list(text):
    """Return cited dates and the untouched locator. Unsupported tails require review."""
    fields = [f.strip() for f in text.split(",")]
    years = []
    for i, field in enumerate(fields):
        if YEAR_RE.fullmatch(field):
            years.append(year_key(field))
        elif years and re.fullmatch(r"[a-z]", field) and re.fullmatch(r"[0-9]{4}[a-z]", years[-1]):
            years.append(years[-1][:-1] + field)
        elif years and LOCATOR.match(field):
            # Subsequent numbers may be part of the locator, but another year or
            # unlabelled dangling name must not disappear into an otherwise valid match.
            if not all(re.fullmatch(r"\d+(?:\s*[-–—]\s*\d+)?", f) and not YEAR_RE.fullmatch(f)
                       for f in fields[i + 1:]):
                return years, None
            return years, ", ".join(fields[i:])
        else:
            return years, None
    return years, ""


def audit(body, references):
    """Reconcile detected candidates. Other reference parsing gaps are reported by the caller."""
    aliases = defaultdict(set)
    citations = []
    confirmed = set()
    possible = set()
    issues = []
    groups = {i: entry["authors"][0] for i, entry in enumerate(references) if len(entry["authors"]) == 1
              and INSTITUTION.intersection(group_words(entry["authors"][0]))}
    keys = [[norm(a) for a in entry["authors"]] for entry in references]
    for i, name in groups.items():
        keys[i] = [group_key(name)]
    group_names = sorted(set(groups.values()), key=len, reverse=True)
    full_names = {group_key(name) for name in group_names}

    def row(status, text, location, **extra):
        item = {"text": text, "location": location, "matches": [], "status": status, **extra}
        citations.append(item)

    def record(label, dates, text, location, secondary=""):
        label = QUALIFIER.sub("", label.strip())
        alias = re.fullmatch(r"(.+?)\s+\[([^\[\]]+)\]", label)
        if alias:
            label = alias[1].strip()
        years, locator = date_list(dates)
        if not years or locator is None or not looks_like_name(label):
            row("unresolved", text, location)
            return
        canonical = group_key(label)
        if canonical in full_names:
            candidates = [i for i in groups if keys[i] == [canonical]]
        else:
            candidates = authors_for(label, keys, aliases)
        if alias:
            short = alias[2].strip()
            # A bracketed editorial note or an unmatched full name cannot authorize
            # matching a later short label. Require a dated record of the named body.
            legitimate = {i for i in possible_groups(short, groups) if i in candidates}
            if not any(i in legitimate and year_key(references[i]["year"]) in years for i in candidates):
                row("unresolved", text, location)
                return
            aliases[norm(short)].add(canonical)
        # Equal surnames can represent different people. Use checked bibliography
        # initials when the citation explicitly supplies them; do not infer them.
        initialed = re.fullmatch("(" + INITIALS + r")\s+(.+)", label)
        unknown_initials = set()
        if not candidates and initialed:
            surname_rows = authors_for(initialed[2], keys, aliases)
            wanted = "".join(c for c in norm(initialed[1]) if c.isalpha())
            for i in surname_rows:
                initials = reference_initials(references[i])
                if not initials:
                    unknown_initials.add(i)
                if not initials or initials == wanted:
                    candidates.append(i)
        for year in years:
            dated = [i for i in candidates if year_key(references[i]["year"]) == year]
            details = {"author": label, "year": year, "locator": locator}
            if secondary:
                details["primary_mentioned"] = secondary
            conflicting_alias = len(aliases.get(norm(label), ())) > 1
            if conflicting_alias or len(dated) > 1 or unknown_initials.intersection(dated):
                selected = candidates if conflicting_alias else dated
                possible.update(selected)
                row("ambiguous", text, location, matches=[references[i]["location"] for i in selected], **details)
            elif dated:
                confirmed.add(dated[0])
                row("matched", text, location, matches=[references[dated[0]]["location"]], **details)
            elif candidates:
                possible.update(candidates)
                suggestions = [{"location": references[i]["location"], "year": references[i]["year"]} for i in candidates]
                row("year_mismatch", text, location, suggestions=suggestions, **details)
            else:
                alternatives = [i for i in possible_groups(label, groups) if year_key(references[i]["year"]) == year]
                if alternatives:
                    possible.update(alternatives)
                    suggestions = [{"location": references[i]["location"], "authors": references[i]["authors"],
                                    "year": references[i]["year"]} for i in alternatives]
                    row("possible_group_author", text, location, suggestions=suggestions, **details)
                else:
                    row("missing_reference", text, location, **details)

    for block in body:
        line, location = block["text"], block["location"]
        residual = PARENS.sub(" ", line)
        for fragment in re.finditer(r"\([^()]*\)|\([^()]*$|^[^()]*\)", residual):
            if YEAR_RE.search(fragment[0]):
                issues.append({"code": "incomplete_or_nested_parentheses", "location": location,
                               "detail": fragment[0].strip()})
        for match in PARENS.finditer(line):
            content = match[1].strip()
            # Parse immediately adjacent narrative text only when a year or alias needs it.
            if re.fullmatch(ALIAS, content):
                name = narrative_name(line[:match.start()], group_names)
                if group_key(name) in full_names and possible_groups(content, {0: name}):
                    aliases[norm(content)].add(group_key(name))
                continue
            segments = [part.strip() for part in content.split(";")]
            has_date = any(YEAR_RE.search(part) for part in segments)
            for original in segments:
                part = original
                # Recruitment/reporting windows are common in methods paragraphs.
                # A comma after a surname such as May still enters normal citation matching.
                if MONTH_RANGE.fullmatch(part):
                    continue
                personal = PERSONAL.search(part)
                if personal:
                    name = part[:personal.start()].strip() or narrative_name(line[:match.start()], group_names)
                    if name and YEAR_RE.search(part[personal.end():]):
                        row("personal_communication", original, location)
                    else:
                        row("unresolved", part, location)
                    continue
                secondary = ""
                marker = SECONDARY.search(part)
                if marker:
                    secondary, part = part[:marker.start()].strip(), part[marker.end():].strip()
                    if YEAR_RE.fullmatch(secondary):
                        name = narrative_name(line[:match.start()], group_names)
                        secondary = f"{name} ({secondary})".strip()
                date = YEAR_RE.search(part)
                if not date:
                    if has_date and len(segments) > 1:
                        row("unresolved", part, location)
                    continue
                before = part[:date.start()].strip()
                if not before and len(segments) == 1:
                    name = narrative_name(line[:match.start()], group_names)
                    if name:
                        record(name, part, f"{name} ({part})", location)
                    else:
                        row("unresolved", match[0], location)
                    continue
                if not before.endswith(","):
                    row("unresolved", part, location)
                    continue
                author = before[:-1].strip()
                if re.fullmatch(ALIAS, author) and len(segments) == 1:
                    # e.g. "World Health Organization (WHO, 2020)". A stand-alone
                    # abbreviation in ordinary prose must not infer a full author.
                    name = narrative_name(line[:match.start()], group_names)
                    if group_key(name) in full_names and possible_groups(author, {0: name}):
                        aliases[norm(author)].add(group_key(name))
                record(author, part[date.start():], original, location, secondary)

    if not citations:
        issues.append({"code": "no_detected_citations", "detail": "No supported author/date citation was found."})
    uncited = [entry for i, entry in enumerate(references) if i not in confirmed and i not in possible]
    unconfirmed = [entry for i, entry in enumerate(references) if i in possible and i not in confirmed]
    flagged = any(item["status"] not in {"matched", "personal_communication"} for item in citations)
    return {"status": "needs_review" if issues or flagged or uncited else "matched",
            "citations": citations, "uncited": uncited, "unconfirmed": unconfirmed, "issues": issues}
