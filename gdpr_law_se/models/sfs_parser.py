# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Parsing of the plain-text rendering of an SFS act from Riksdagen.

WHY a plain module instead of model methods: segmentation is pure text work
with rules that are easy to get wrong, and it must be testable against a
stored copy of the act without a database or a network call.

The text format is one block per paragraph, separated by blank lines, with
lines wrapped at the page width. Structure is carried by convention only:

    2 kap. Rättslig grund för behandling av personuppgifter

    Rättslig förpliktelse

    1 § Personuppgifter får behandlas med stöd av artikel ...

    Uppgift av allmänt intresse och myndighetsutövning

    2 § Personuppgifter får behandlas med stöd av artikel ...

Three things are easy to get wrong and are handled explicitly:

1. A chapter line is only a chapter when it stands alone in its block. The
   running text contains `2-5 kap. denna lag ska inte tillämpas` and
   `6 kap. 8 § första stycket får överklagas`, and neither begins a chapter.
2. A marginal heading (`Rättslig förpliktelse`) is printed BEFORE the
   provision it belongs to, so it must be attached forward, not to the
   provision that happens to precede it.
3. A provision may be printed twice with the same number: once as ceasing to
   apply (`/Upphör att gälla U:<date>/`) and once as entering into force
   (`/Träder i kraft I:<date>/`). Both are kept; the marker decides the
   validity period.
"""

import re

CHAPTER_RE = re.compile(r"^(\d{1,2})\s+kap\.\s+\S")
PROVISION_RE = re.compile(
    r"^(?P<section>\d{1,2})(?:\s+(?P<suffix>[a-z]))?\s*§(?P<rest>.*)$"
)
MARKER_RE = re.compile(
    r"/(?P<kind>Upphör att gälla U|Träder i kraft I):(?P<date>\d{4}-\d{2}-\d{2})/"
)
TRANSITIONAL = "Övergångsbestämmelser"
SENTENCE_END = (".", ":", ";", ",")


def sfs_to_doc_id(designation):
    """'2018:218' -> 'sfs-2018-218'.

    Riksdagen keeps the number unpadded (`sfs-2006-804`, never `sfs-2006-0804`),
    so the designation is only split on the colon — it is not a date and must
    not be zero-padded.
    """
    year, _, number = (designation or "").strip().partition(":")
    if not year.isdigit() or not number.isdigit():
        return False
    return "sfs-%s-%s" % (year, number)


def doc_id_to_sfs(doc_id):
    """'sfs-2018-218' -> '2018:218'."""
    match = re.match(r"^sfs-(\d{4})-(\d+)$", (doc_id or "").strip())
    if not match:
        return False
    return "%s:%s" % (match.group(1), match.group(2))


def normalize(text):
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def _blocks(lines):
    """Join wrapped lines of one block; keep blocks apart.

    Lines inside a block are joined with a single space because the wrapping
    is a page-width artefact, not content.
    """
    blocks, current = [], []
    for line in lines:
        stripped = line.strip()
        if stripped:
            current.append(stripped)
        elif current:
            blocks.append(" ".join(current))
            current = []
    if current:
        blocks.append(" ".join(current))
    return blocks


def _is_chapter_line(lines, index):
    """A chapter heading stands alone between blank lines and holds no `§`."""
    line = lines[index].strip()
    if not CHAPTER_RE.match(line) or "§" in line:
        return False
    if index and lines[index - 1].strip():
        return False
    if index + 1 < len(lines) and lines[index + 1].strip():
        return False
    return True


def _is_heading(block):
    """A marginal heading is a bare phrase; prose ends with a punctuation mark."""
    return not block.rstrip().endswith(SENTENCE_END)


def _chapters(lines):
    """Split the act into [(chapter_number, [lines])], stopping at the
    transitional provisions (which have no chapter and renumber from 1)."""
    chapters, number, buffer = [], None, []
    for index, line in enumerate(lines):
        if _is_chapter_line(lines, index):
            if number is not None:
                chapters.append((number, buffer))
            number, buffer = int(line.split()[0]), []
            continue
        if line.strip().startswith(TRANSITIONAL):
            break
        if number is not None:
            buffer.append(line)
    if number is not None:
        chapters.append((number, buffer))
    return chapters


def _finalize(provision, default_valid_from):
    body = "\n\n".join(provision.pop("blocks"))
    provision["text"] = body
    if not provision["valid_from"]:
        provision["valid_from"] = default_valid_from
    return provision


def parse_provisions(text, default_valid_from=None):
    """Segment an SFS text into provisions.

    Returns a list of dicts with chapter, section, section_suffix, heading,
    text, valid_from, valid_to and raw_marker. `default_valid_from` is the
    date the act entered into force; it applies to every provision that
    carries no marker of its own.
    """
    lines = [line.rstrip() for line in normalize(text).split("\n")]
    provisions = []
    for chapter, chapter_lines in _chapters(lines):
        current, carried, preamble = None, False, []
        for block in _blocks(chapter_lines):
            match = PROVISION_RE.match(block)
            if not match:
                if current is None:
                    preamble.append(block)
                else:
                    current["blocks"].append(block)
                continue
            if current is not None:
                # A bare phrase at the end of a provision is the heading of the
                # NEXT one, printed before its number.
                if current["blocks"] and _is_heading(current["blocks"][-1]):
                    carried = current["blocks"].pop()
                provisions.append(_finalize(current, default_valid_from))
            heading = carried
            if not heading and preamble:
                if _is_heading(preamble[-1]):
                    heading = preamble[-1]
                preamble = []
            carried = False
            rest = match.group("rest")
            markers = MARKER_RE.findall(rest)
            valid_from, valid_to = default_valid_from, False
            for kind, date in markers:
                if kind.startswith("Träder"):
                    valid_from = date
                else:
                    valid_to = date
            body = MARKER_RE.sub("", rest).strip()
            current = {
                "chapter": chapter,
                "section": int(match.group("section")),
                "section_suffix": match.group("suffix") or "",
                "raw_marker": " ".join(
                    "/%s:%s/" % (kind, date) for kind, date in markers
                ),
                "valid_from": valid_from,
                "valid_to": valid_to,
                "heading": heading or False,
                "blocks": [body] if body else [],
            }
        if current is not None:
            if current["blocks"] and _is_heading(current["blocks"][-1]):
                # Nothing follows this provision: a trailing bare phrase is a
                # dangling heading, not part of the provision text.
                current["blocks"].pop()
            provisions.append(_finalize(current, default_valid_from))
    return provisions
