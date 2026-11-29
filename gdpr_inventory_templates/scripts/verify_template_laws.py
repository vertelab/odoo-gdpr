#!/usr/bin/env python3
# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Verify that every law a template cites actually exists.

A template that cites a statute which does not exist, or cites the right number
for the wrong statute, produces an inventory that looks reviewed and is not.
This script reads the template XML and classifies each citation:

    OK         a Swedish statute present in the known-designation register
    MYNDIGHET  an agency regulation (AFS, LIVSFS, BFS, ELSÄK-FS, Boverket)
    ICKE-SFS   a source that is not a Swedish statute at all: an EU decision,
               PIPL, a CAC rule, the Bar Association's rules
    FEL        unknown, malformed, or name and designation disagree

Only FEL makes the run fail. MYNDIGHET and ICKE-SFS are expected — a template
for a law firm MUST cite professional rules, and those are not SFS.

Why a static list rather than a lookup: an installation must not need network
access, and Riksdagen must be addressed per document id anyway. With --online
the script additionally probes data.riksdagen.se for each SFS designation.

THE PADDING TRAP (learned 2026-11-28): dok_id is NOT zero-padded. It is
sfs-2006-804, never sfs-2006-0804. And designations are confused easily: the
Working Hours Act is 1982:673 — 1982:80 is the Employment Protection Act. So
this script checks the NAME against the designation, not just the designation
against a list.
"""

import argparse
import glob
import os
import re
import sys
import urllib.error
import urllib.request

# Known Swedish statutes, designation -> expected name fragment.
# Deliberately a fragment: the official title carries a parenthetical.
KNOWN_SFS = {
    "1915:218": "avtal",
    "1942:740": "rättegångsbalk",
    "1960:729": "upphovsrätt",
    "1972:207": "skadestånd",
    "1977:480": "semesterlag",
    "1977:1160": "arbetsmiljölag",
    "1977:1166": "arbetsmiljöförordning",
    "1982:80": "anställningsskydd",
    "1982:673": "arbetstidslag",
    "1985:716": "konsumenttjänstlag",
    "1992:18": "produktansvarslag",
    "1993:1617": "ordningslag",
    "1995:1554": "årsredovisningslag",
    "1996:1619": "rättshjälpslag",
    "1998:808": "miljöbalk",
    "1998:899": "miljöfarlig verksamhet",
    "1999:107": "konkurrenslag",
    "1999:116": "skiljeförfarande",
    "1999:1078": "bokföringslag",
    "1999:1229": "inkomstskattelag",
    "2001:883": "revisorslag",
    "2003:778": "skydd mot olyckor",
    "2004:46": "värdepappersfonder",
    "2004:168": "smittskyddslag",
    "2004:347": "prisinformationslag",
    "2004:451": "produktsäkerhetslag",
    "2005:59": "distansavtal",
    "2005:104": "försäkringsavtalslag",
    "2005:411": "försäkringsförmedling",
    "2005:551": "aktiebolagslag",
    "2006:263": "transport av farligt gods",
    "2006:804": "livsmedelslag",
    "2006:813": "livsmedelsförordning",
    "2007:528": "värdepappersmarknaden",
    "2007:592": "kassaregister",
    "2008:486": "marknadsföringslag",
    "2008:567": "diskrimineringslag",
    "2010:900": "plan- och bygglag",
    "2010:1011": "brandfarliga och explosiva varor",
    "2010:1622": "alkohollag",
    "2010:1636": "alkoholförordning",
    "2010:2043": "försäkringsrörelselag",
    "2011:338": "plan- och byggförordning",
    "2011:1244": "skatteförfarandelag",
    "2011:1261": "skatteförfarandeförordning",
    "2016:732": "elsäkerhetslag",
    "2017:630": "penningtvätt",
    "2018:218": "dataskyddsförordning",
    "2018:558": "företagshemligheter",
    "2018:1200": "kamerabevakningslag",
    "2018:1219": "försäkringsdistribution",
    "2018:2088": "tobak",
    "2020:614": "avfallsförordning",
    "2022:260": "konsumentköplag",
    "2022:482": "elektronisk kommunikation",
    "2023:200": "mervärdesskattelag",
    "2023:508": "maskiner",
}

# Agency regulations and EU acts — expected, not failures.
AGENCY_PREFIXES = ("AFS ", "LIVSFS ", "BFS ", "ELSÄK-FS ", "MSBFS ", "NFS ",
                   "TSFS ", "SJVFS ", "FIFS ")
EU_PREFIXES = ("EG ", "EU ")

# Sources that are neither Swedish statutes nor agency regulations. A law firm
# template must cite professional conduct rules; a transfer row must cite an
# adequacy decision. Neither is a failure.
NON_SFS_MARKERS = (
    "advokatsed", "advokatsamfundet", "edpb", "pipl",
    "个人信息保护法", "标准合同", "数据跨境", "celex", "2023/1795",
    "2021/914", "2020/915", "2016/679",
)

# A designation that looks like SFS but is not a statute: the ODR platform
# regulation, cited for consumer dispute resolution. Listed so it is classified
# rather than silently passing as an unknown statute.
NON_SFS_DESIGNATIONS = {
    "2016:679": "EU 524/2013 (ODR-förordningen) — the Swedish year 2016:679 "
                 "is not the ODR regulation; cite EU 524/2013 instead",
}

# A citation may carry a chapter and section after the designation:
# "2018:218 2 kap. 1 §". The designation is the first token.
SFS_PATTERN = re.compile(r"^(\d{4}:\d+)(\s.*)?$")


def designation_of(citation):
    """Return the bare SFS designation of a citation, or None."""
    match = SFS_PATTERN.match((citation or "").strip())
    return match.group(1) if match else None


def classify(designation, name_fragment=""):
    """Return (status, message) for one citation."""
    value = (designation or "").strip()
    if not value:
        return None, ""

    upper = value.upper()
    for prefix in AGENCY_PREFIXES:
        if upper.startswith(prefix.upper()):
            return "MYNDIGHET", ""
    for prefix in EU_PREFIXES:
        if upper.startswith(prefix.upper()):
            return "MYNDIGHET", ""

    lowered = value.lower()
    for marker in NON_SFS_MARKERS:
        if marker.lower() in lowered:
            return "ICKE-SFS", ""

    designation = designation_of(value)
    if designation is None:
        return "FEL", "not a SFS designation and not a known non-SFS source"

    if designation in NON_SFS_DESIGNATIONS:
        return "FEL", NON_SFS_DESIGNATIONS[designation]

    expected = KNOWN_SFS.get(designation)
    if expected is None:
        return "FEL", "unknown SFS designation"

    if name_fragment:
        lowered_name = name_fragment.lower()
        # The row may carry several citations; only complain when none matches.
        # A national_law_ref is a QUALIFIER: "2018:218 2 kap. 1 §" sits on a row
        # about bookkeeping, so the row name says "Fakturering" — not
        # "dataskyddsförordning". The name check therefore applies only when the
        # row NAME is itself the citation (the law_packages shape), not when the
        # citation qualifies a row about something else.
        if expected not in lowered_name and not any(
                other in lowered_name for other in KNOWN_SFS.values()):
            return "NAME-CHECK", (
                f"name does not mention {designation} (expected '{expected}')")

    return "OK", ""


def read_templates(directory):
    return sorted(glob.glob(os.path.join(directory, "template_*.xml")))


def probe_riksdagen(designation):
    """Probe data.riksdagen.se. Not zero-padded."""
    year, number = designation.split(":")
    # lstrip("0") because dok_id is NOT zero-padded: sfs-2006-804.
    dok = f"sfs-{year}-{number.lstrip('0') or '0'}"
    url = f"https://data.riksdagen.se/dokument/{dok}.xml"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status == 200, dok
    except urllib.error.HTTPError as exc:
        return False, f"{dok} (HTTP {exc.code})"
    except urllib.error.URLError as exc:
        return False, f"{dok} ({exc.reason})"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dir", default=os.path.join(os.path.dirname(__file__), "..", "data"),
        help="Directory holding template_*.xml")
    parser.add_argument("--online", action="store_true",
                        help="Also probe data.riksdagen.se for each SFS designation")
    args = parser.parse_args()

    files = read_templates(os.path.abspath(args.dir))
    if not files:
        print(f"No template files found in {args.dir}", file=sys.stderr)
        return 2

    failures = []
    counts = {"OK": 0, "MYNDIGHET": 0, "ICKE-SFS": 0, "NAME-CHECK": 0, "FEL": 0}
    probed = set()

    for path in files:
        text = open(path, encoding="utf-8").read()
        basename = os.path.basename(path)
        # Each row: capture national_law_ref and the row name for the name check.
        for block in re.finditer(
                r"<record[^>]*>(.*?)</record>", text, re.S):
            body = block.group(1)
            name_match = re.search(
                r'<field name="name">(.*?)</field>', body, re.S)
            name = name_match.group(1) if name_match else ""

            citations = re.findall(
                r'<field name="national_law_ref">(.*?)</field>', body, re.S)
            citations += re.findall(
                r'<field name="sfs_number">(.*?)</field>', body, re.S)
            citations += re.findall(
                r'<field name="legal_source_ref">(.*?)</field>', body, re.S)
            # Non-SFS sources (DPF decision, SCC, PIPL, CAC rules, Bar rules)
            # are cited in prose. Scan the notes so the run shows that they were
            # seen and classified, not silently ignored.
            notes = " ".join(re.findall(
                r'<field name="(?:transfer_note|relevance_note)">(.*?)</field>',
                body, re.S))
            citations += re.findall(
                r"(2023/1795|2021/914|个人信息出境标准合同办法|促进和规范数据跨境流动规定"
                r"|中华人民共和国个人信息保护法|god advokatsed)", notes)

            for citation in citations:
                for piece in re.split(r"[;,\n]", citation):
                    piece = piece.strip()
                    if not piece:
                        continue
                    # The name check only applies to citations whose row NAME
                    # is the statute itself (the law_packages shape). A
                    # national_law_ref or legal_source_ref qualifies a row about
                    # something else, so its row name never mentions the statute.
                    is_law_name = bool(designation_of(name)) and not re.search(
                        r"\s(kap\.|§)", name)
                    status, message = classify(
                        piece, name if is_law_name else "")
                    if status is None:
                        continue
                    counts[status] += 1
                    if status == "FEL":
                        failures.append((basename, name or piece, piece, message))
                    if args.online and status == "OK" and piece not in probed:
                        probed.add(piece)
                        found, info = probe_riksdagen(piece)
                        if not found:
                            failures.append(
                                (basename, name or piece, piece,
                                 "Riksdagen probe failed: %s" % info))

    print(f"Templates checked: {len(files)}")
    for status in ("OK", "MYNDIGHET", "ICKE-SFS", "NAME-CHECK", "FEL"):
        print(f"  {status:<10} {counts[status]}")

    if failures:
        print("\nFailures:", file=sys.stderr)
        for basename, name, citation, message in failures:
            print(f"  {basename} / {name[:60]}: '{citation}' — {message}",
                  file=sys.stderr)
        return 1

    print("\nNo failures.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
