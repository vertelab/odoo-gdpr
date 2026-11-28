#!/usr/bin/env python3
# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests for the GDPR PDF extractor.

Runs without Odoo and without pytest:

    python3 scripts/test_extract.py

The assertions are deliberately about SPECIFIC provisions, not about counts
alone. A count can be right while the segmentation is wrong — the first
version of this script produced 99 articles and 99 recitals, but recitals
100–173 were missing because the marker pattern required a newline after the
number. Counts alone would have passed that.
"""

import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import pymupdf  # noqa: E402

from extract_gdpr_pdf import (  # noqa: E402
    split_articles,
    split_recitals,
    strip_furniture,
    main,
)

REPO = Path(__file__).resolve().parent.parent
PDF = REPO / "gdpr_inventory" / "docs" / "CELEX_32016R0679_SV_TXT.pdf"

failures = []


def check(name, condition, detail=""):
    if condition:
        print("ok   %s" % name)
    else:
        print("FAIL %s %s" % (name, detail))
        failures.append(name)


def records(path, model):
    root = ET.parse(path).getroot()
    out = []
    for record in root.iter("record"):
        if record.get("model") != model:
            continue
        fields = {"id": record.get("id")}
        for field in record:
            fields[field.get("name")] = field.text or field.get("ref") or ""
        out.append(fields)
    return out


def main_test():
    document = pymupdf.open(PDF)
    full, footnotes = strip_furniture(document)

    # --- furniture -------------------------------------------------------
    check(
        "furniture removed from body",
        "Europeiska unionens officiella tidning\nSV" not in full,
    )
    check("page marker removed from body", "L 119/" not in full)
    check("footnotes were captured separately", len(footnotes) > 1000)

    # --- articles --------------------------------------------------------
    articles = split_articles(full)
    numbers = [number for number, _ in articles]
    check("articles are 1..99", numbers == list(range(1, 100)), str(numbers[:5]))
    check(
        "no sentence carries a page break",
        not any("\n4.5.2016" in raw for _, raw in articles),
    )

    # --- recitals --------------------------------------------------------
    recitals = split_recitals(full)
    recital_numbers = [number for number, _ in recitals]
    check(
        "recitals are 1..173",
        recital_numbers == list(range(1, 174)),
        str(recital_numbers[-3:]),
    )

    # --- write and read back ---------------------------------------------
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        sys.argv = [
            "extract_gdpr_pdf.py",
            "--pdf",
            str(PDF),
            "--out",
            str(out),
        ]
        main()
        article_records = records(out / "gdpr_law_articles.xml", "gdpr.law.article")
        paragraph_records = records(
            out / "gdpr_law_articles.xml", "gdpr.law.article.paragraph"
        )
        point_records = records(
            out / "gdpr_law_articles.xml", "gdpr.law.article.paragraph.point"
        )
        recital_records = records(out / "gdpr_law_recitals.xml", "gdpr.law.recital")

    check("99 article records", len(article_records) == 99, str(len(article_records)))
    check("173 recital records", len(recital_records) == 173, str(len(recital_records)))
    check(
        "every article has a heading",
        all(record["heading"].strip() for record in article_records),
    )

    # --- article 6.1 has exactly six points ------------------------------
    article_6 = [r for r in article_records if r["article_no"] == "6"]
    check("article 6 exists", len(article_6) == 1)
    check(
        "article 6 heading",
        article_6 and "Laglig behandling" in article_6[0]["heading"],
        article_6[0]["heading"] if article_6 else "",
    )

    para_6_1 = [p for p in paragraph_records if p["id"] == "law_article_6_para_1"]
    check("article 6 paragraph 1 exists", len(para_6_1) == 1)
    points_6_1 = [p for p in point_records if p["paragraph_id"] == "law_article_6_para_1"]
    check(
        "article 6.1 has exactly six points (not twelve)",
        len(points_6_1) == 6,
        "got %d: %s" % (len(points_6_1), [p["letter"] for p in points_6_1]),
    )
    check(
        "article 6.1 points are a-f",
        [p["letter"] for p in points_6_1] == list("abcdef"),
        str([p["letter"] for p in points_6_1]),
    )

    point_6_1_f = [p for p in points_6_1 if p["letter"] == "f"]
    check("article 6.1(f) exists", len(point_6_1_f) == 1)
    if point_6_1_f:
        text = point_6_1_f[0]["text"]
        check(
            "article 6.1(f) starts with the legitimate-interests clause",
            text.startswith(
                "Behandlingen är nödvändig för ändamål som rör den "
                "personuppgiftsansvariges"
            ),
            text[:80],
        )
        check(
            "article 6.1(f) carries no point marker",
            not re.match(r"^[a-z]\)", text),
            text[:20],
        )

    # --- article 6 paragraph 1 keeps only the introductory sentence ------
    if para_6_1:
        check(
            "article 6.1 paragraph text is the intro only",
            para_6_1[0]["text"].startswith("Behandling är endast laglig"),
            para_6_1[0]["text"][:60],
        )

    # --- article 17 and 30 exist with their provisions -------------------
    article_17 = [r for r in article_records if r["article_no"] == "17"]
    check(
        "article 17 is the right to erasure",
        article_17 and "radering" in article_17[0]["heading"],
        article_17[0]["heading"] if article_17 else "",
    )

    article_30 = [r for r in article_records if r["article_no"] == "30"]
    check(
        "article 30 is the record of processing",
        article_30 and "Register" in article_30[0]["heading"],
        article_30[0]["heading"] if article_30 else "",
    )
    points_30_1 = [
        p for p in point_records if p["paragraph_id"] == "law_article_30_para_1"
    ]
    check(
        "article 30.1 has points a-g",
        [p["letter"] for p in points_30_1] == list("abcdefg"),
        str([p["letter"] for p in points_30_1]),
    )
    point_30_1_d = [p for p in points_30_1 if p["letter"] == "d"]
    check(
        "article 30.1(d) is categories of recipients",
        point_30_1_d and "mottagare" in point_30_1_d[0]["text"],
        point_30_1_d[0]["text"][:60] if point_30_1_d else "",
    )

    # --- the last articles are not swallowed by the signature block ------
    for number in ("97", "98", "99"):
        article = [r for r in article_records if r["article_no"] == number]
        check(
            "article %s has a heading" % number,
            article and article[0]["heading"].strip(),
            article[0]["heading"] if article else "missing",
        )

    # --- no footnote text leaked into an article -------------------------
    all_text = " ".join(r.get("text", "") for r in point_records + paragraph_records)
    check(
        "no footnote marker in article text",
        "(1) Europaparlamentets och rådets direktiv" not in all_text,
    )
    check("no page marker in article text", "L 119/" not in all_text)

    print()
    if failures:
        print("%d FAILED: %s" % (len(failures), ", ".join(failures)))
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main_test())
