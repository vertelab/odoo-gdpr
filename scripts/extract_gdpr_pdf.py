#!/usr/bin/env python3
# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Extract Regulation (EU) 2016/679 from the PDF bundled with gdpr_inventory.

WHY: the regulation is already in the repository, as the authentic EUT
publication (L 119/1, 4.5.2016, Swedish, `author = Publications Office`).
It is not fetched over the network — EUR-Lex answers 202 with an empty body
behind an AWS WAF challenge, and the CELLAR RDF is 62 MB of ontology. The
PDF is the source of record; this script turns it into data XML once, at
development time. It is NOT listed in the manifest and never runs on
install.

LAYOUT FACTS this script depends on (measured, not assumed):

* Every one of the 88 pages carries the same running furniture:
  `4.5.2016 / L 119/<page> / Europeiska unionens officiella tidning / SV`.
  It sits inside articles and splits sentences, so it must go before any
  segmentation.
* Footnotes sit AFTER the furniture on the page, so splitting on the
  furniture leaves the footnotes as a separate tail.
* The 173 recitals precede `Artikel 1`; articles 1–99 follow.
* Numbered paragraphs are `N.` on their own line; lettered points are
  `a)  ` with two spaces (but `e) ` with one — both must match).
* A lettered list also appears in paragraphs 2 and 4 of some articles, so
  point extraction must be scoped to ONE paragraph.

USAGE
    python3 scripts/extract_gdpr_pdf.py \\
        --pdf gdpr_inventory/docs/CELEX_32016R0679_SV_TXT.pdf \\
        --out gdpr_law/data
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

try:
    import pymupdf
except ImportError:  # pragma: no cover - dev-time only
    sys.exit("pymupdf is required: pip install pymupdf --break-system-packages")

FURNITURE = re.compile(
    r"4\.5\.2016\s*\n"
    r"L 119/\d+\s*\n"
    r"Europeiska unionens officiella tidning\s*\n"
    r"SV\s*\n"
)

ARTICLE_START = re.compile(r"\nArtikel (\d{1,2}) \n")
# A recital marker is `(N)` at the start of a line. Two layouts occur: the
# marker alone on its line followed by the text, and the marker followed by
# the text on the SAME line (`(100)  För att förbättra ...`). Both must match,
# and the marker must not be followed by a digit — otherwise `(1)` would also
# match the beginning of `(173)`.
RECITAL_START = re.compile(r"\n\((\d{1,3})\)(?!\d)\s*")
PARAGRAPH_START = re.compile(r"\n(\d{1,2})\.\n")
POINT_START = re.compile(r"\n([a-z])\)\s+")

# A footnote block begins with `(N) ` at the start of a line and runs to the
# end of the page tail. The first footnote is the marker; the rest follow.
FOOTNOTE_START = re.compile(r"^\(\d+\)\s", re.M)

EXPECTED_ARTICLES = 99
EXPECTED_RECITALS = 173


def strip_furniture(pages):
    """Return (body_text, footnotes) with running headers removed.

    Splitting on the furniture keeps the page tail — which is exactly where
    the footnotes live — separate from the body.
    """
    bodies = []
    footnotes = []
    for page in pages:
        text = page.get_text()
        match = FURNITURE.search(text)
        if match:
            bodies.append(text[: match.start()])
            tail = text[match.end() :]
            if tail.strip():
                footnotes.append(tail.strip())
        else:
            bodies.append(text)
    return "".join(bodies), "\n".join(footnotes)


def join_lines(text):
    """Rejoin hard-wrapped lines into paragraphs.

    The PDF wraps at ~110 characters. A line that does not end a sentence
    continues on the next. Hyphenation is soft (U+00AD) in this document, so
    a soft hyphen is removed and the word rejoined without a space.
    """
    out = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if out and not out[-1].endswith((".", ":", ";", "?", "!")) and not line[0].isupper():
            if out[-1].endswith("\u00ad"):
                out[-1] = out[-1][:-1] + line
            else:
                out[-1] = out[-1] + " " + line
        else:
            out.append(line)
    return " ".join(out)


def split_articles(full):
    """Split the body into articles, keyed by number.

    The last article ends at the closing formula (`Utfärdad i Bryssel`), not
    at end of file — otherwise articles 97–99 absorb the signature block.
    """
    start = full.find("\nArtikel 1 \n")
    if start < 0:
        raise SystemExit("could not find 'Artikel 1' — layout changed?")
    end = full.find("Utfärded i Bryssel")
    if end < 0:
        end = full.find("Utfärdad i Bryssel")
    if end < 0:
        end = len(full)
    body = full[start:end]

    marks = [(m.start(), int(m.group(1))) for m in ARTICLE_START.finditer(body)]
    seen = set()
    ordered = []
    for pos, number in marks:
        if number not in seen:
            seen.add(number)
            ordered.append((pos, number))

    articles = []
    for index, (pos, number) in enumerate(ordered):
        stop = ordered[index + 1][0] if index + 1 < len(ordered) else len(body)
        articles.append((number, body[pos:stop]))
    return articles


def split_recitals(full):
    start = full.find("\nArtikel 1 \n")
    zone = full[:start]
    marks = [(m.start(), int(m.group(1))) for m in RECITAL_START.finditer(zone)]
    seen = set()
    ordered = []
    for pos, number in marks:
        if number not in seen:
            seen.add(number)
            ordered.append((pos, number))
    recitals = []
    for index, (pos, number) in enumerate(ordered):
        stop = ordered[index + 1][0] if index + 1 < len(ordered) else len(zone)
        recitals.append((number, zone[pos:stop]))
    return recitals


def split_article_body(raw):
    """Return (heading, [(paragraph_no, text)]) for one article block.

    Paragraph 1 has no `1.` marker — the article starts with the marker only
    for paragraphs 2 and up in some articles but with `1.` in most. Both are
    handled: text before the first marker becomes paragraph 1.
    """
    lines = raw.split("\n")
    # Line 0 is empty (the split left the leading newline), line 1 is
    # `Artikel N `, line 2 is the heading.
    heading = lines[2].strip() if len(lines) > 2 else ""
    rest = "\n".join(lines[2:])

    marks = [(m.start(), int(m.group(1))) for m in PARAGRAPH_START.finditer(rest)]
    paragraphs = []
    if not marks:
        return heading, [(1, join_lines(rest))]

    # Text before the first marker: the heading plus any preamble.
    first = marks[0][0]
    preamble = rest[:first]
    for index, (pos, number) in enumerate(marks):
        stop = marks[index + 1][0] if index + 1 < len(marks) else len(rest)
        paragraphs.append((number, rest[pos:stop]))

    if preamble.strip() and preamble.strip() != heading:
        # The preamble is paragraph 1 when the markers start at 2.
        if paragraphs and paragraphs[0][0] == 1:
            paragraphs[0] = (1, preamble + paragraphs[0][1])
        else:
            paragraphs.insert(0, (1, preamble))
    return heading, paragraphs


def split_points(paragraph_text):
    """Return [(letter, text)] for the points inside ONE paragraph.

    Scoping to a single paragraph is what stops the lettered lists in
    paragraphs 2 and 4 of article 6 from being attributed to paragraph 1.
    """
    marks = [(m.start(), m.group(1)) for m in POINT_START.finditer(paragraph_text)]
    if not marks:
        return []
    points = []
    for index, (pos, letter) in enumerate(marks):
        stop = marks[index + 1][0] if index + 1 < len(marks) else len(paragraph_text)
        points.append((letter, join_lines(paragraph_text[pos:stop])))
    return points


def strip_paragraph_marker(text):
    return PARAGRAPH_START.sub("", text, count=1).strip()


def xml_text(value):
    return escape(value or "")


def write_articles(articles, out_path, source_xmlid):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<odoo>",
        '    <data noupdate="1">',
    ]
    for number, raw in articles:
        heading, paragraphs = split_article_body(raw)
        lines.append(
            '        <record id="law_article_%d" model="gdpr.law.article">'
            % number
        )
        lines.append("            <field name=\"article_no\">%d</field>" % number)
        lines.append(
            "            <field name=\"heading\">%s</field>" % xml_text(heading)
        )
        lines.append(
            '            <field name="source_id" ref="%s"/>' % source_xmlid
        )
        lines.append("        </record>")
        for para_no, para_text in paragraphs:
            body = strip_paragraph_marker(para_text)
            if not body:
                continue
            xmlid = "law_article_%d_para_%d" % (number, para_no)
            lines.append(
                '        <record id="%s" model="gdpr.law.article.paragraph">' % xmlid
            )
            lines.append(
                "            <field name=\"article_id\" ref=\"law_article_%d\"/>" % number
            )
            lines.append(
                "            <field name=\"paragraph_no\">%d</field>" % para_no
            )
            points = split_points(para_text)
            if points:
                # The paragraph keeps only the introductory sentence; each
                # point becomes its own record so `6.1(f)` resolves to one row.
                intro = para_text[: POINT_START.search(para_text).start()]
                lines.append(
                    "            <field name=\"text\">%s</field>"
                    % xml_text(join_lines(strip_paragraph_marker(intro)))
                )
            else:
                lines.append(
                    "            <field name=\"text\">%s</field>" % xml_text(body)
                )
            lines.append("        </record>")
            for letter, point_text in points:
                lines.append(
                    '        <record id="%s_%s" model="gdpr.law.article.paragraph.point">'
                    % (xmlid, letter)
                )
                lines.append(
                    "            <field name=\"paragraph_id\" ref=\"%s\"/>" % xmlid
                )
                lines.append(
                    "            <field name=\"letter\">%s</field>" % letter
                )
                lines.append(
                    "            <field name=\"text\">%s</field>"
                    % xml_text(strip_point_marker(point_text))
                )
                lines.append("        </record>")
    lines += ["    </data>", "</odoo>", ""]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def strip_point_marker(text):
    """Remove a leading `a)  ` marker from a point's text.

    The marker has no leading newline here (the segment starts at it), so the
    pattern is anchored to the string start. Two spaces after `a)` is common
    but not universal — `e) ` uses one.
    """
    return re.sub(r"^([a-z])\)\s+", "", text, count=1).strip()


def write_recitals(recitals, out_path, source_xmlid):
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<odoo>",
        '    <data noupdate="1">',
    ]
    for number, raw in recitals:
        body = RECITAL_START.sub("", raw, count=1).strip()
        lines.append(
            '        <record id="law_recital_%d" model="gdpr.law.recital">' % number
        )
        lines.append("            <field name=\"recital_no\">%d</field>" % number)
        lines.append(
            "            <field name=\"text\">%s</field>" % xml_text(join_lines(body))
        )
        lines.append(
            '            <field name="source_id" ref="%s"/>' % source_xmlid
        )
        lines.append("        </record>")
    lines += ["    </data>", "</odoo>", ""]
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--source-xmlid",
        default="gdpr_law.source_eu_gdpr",
        help="XML id of the gdpr.law.source record the data points at",
    )
    args = parser.parse_args()

    document = pymupdf.open(args.pdf)
    full, footnotes = strip_furniture(document)
    articles = split_articles(full)
    recitals = split_recitals(full)

    numbers = [number for number, _ in articles]
    if len(articles) != EXPECTED_ARTICLES or numbers != list(
        range(1, EXPECTED_ARTICLES + 1)
    ):
        raise SystemExit(
            "expected articles 1..%d, got %d (%s)"
            % (EXPECTED_ARTICLES, len(articles), numbers[:10])
        )
    recital_numbers = [number for number, _ in recitals]
    if len(recitals) != EXPECTED_RECITALS or recital_numbers != list(
        range(1, EXPECTED_RECITALS + 1)
    ):
        raise SystemExit(
            "expected recitals 1..%d, got %d (%s)"
            % (EXPECTED_RECITALS, len(recitals), recital_numbers[:10])
        )

    args.out.mkdir(parents=True, exist_ok=True)
    write_articles(articles, args.out / "gdpr_law_articles.xml", args.source_xmlid)
    write_recitals(recitals, args.out / "gdpr_law_recitals.xml", args.source_xmlid)

    digest = hashlib.sha256(args.pdf.read_bytes()).hexdigest()
    print("articles: %d" % len(articles))
    print("recitals: %d" % len(recitals))
    print("footnote text: %d chars" % len(footnotes))
    print("sha256: %s" % digest)
    print("written: %s" % args.out)


if __name__ == "__main__":
    main()
