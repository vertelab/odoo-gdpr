# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Fetching SFS 2018:218 from Riksdagen and reporting what changed.

WHY the act is addressed by document id and never by search: the Riksdagen
search API answers six hits for this act and none of them is the act. The
document id is derived from the designation (`2018:218` -> `sfs-2018-218`),
which is deterministic and verifiable.

WHY fetching and applying are two steps: a sync that writes while it reads
cannot tell the operator what it is about to change. `fetch_act()` retrieves
and stores; `compare()` reports added, changed and removed provisions;
`apply_report()` writes. The wizard puts the report in front of a human in
between.
"""

import hashlib
import logging

import requests
import xmltodict

from odoo import fields
from odoo.exceptions import UserError

from .sfs_parser import doc_id_to_sfs, normalize, parse_provisions, sfs_to_doc_id

_logger = logging.getLogger(__name__)

RIKSDAGEN_DOC = "https://data.riksdagen.se/dokument/"
REQUEST_TIMEOUT = 30
# Riksdagen serves the plain text as UTF-8. The header is not always present in
# the response, so the encoding is stated rather than guessed.
TEXT_ENCODING = "utf-8"


def _get(env, url):
    try:
        response = requests.get(url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as error:
        raise UserError(
            env._("Could not fetch %(url)s: %(error)s", url=url, error=error)
        ) from error
    return response


def _checksum(content):
    return hashlib.sha256(content).hexdigest()


def fetch_act(source):
    """Fetch `.text` and `.xml` for the act and store both as attachments.

    Returns a dict with the parsed provisions and the metadata read from the
    XML. Nothing is written to the provision table here — the raw source is
    stored so that parsing can be re-run without a second network call.
    """
    source.ensure_one()
    doc_id = sfs_to_doc_id(source.sfs)
    if not doc_id:
        raise UserError(
            source.env._(
                "%(name)s has no usable SFS number. The act is addressed by "
                "document id derived from it, never by free-text search.",
                name=source.name,
            )
        )
    text_response = _get(source.env, RIKSDAGEN_DOC + doc_id + ".text")
    xml_response = _get(source.env, RIKSDAGEN_DOC + doc_id + ".xml")
    text_content = text_response.content
    xml_content = xml_response.content
    text = text_content.decode(TEXT_ENCODING, errors="replace")

    document = (
        (xmltodict.parse(xml_content.decode(TEXT_ENCODING, errors="replace")) or {})
        .get("dokumentstatus", {})
        .get("dokument", {})
    )
    if doc_id_to_sfs(document.get("dok_id") or "") != source.sfs:
        raise UserError(
            source.env._(
                "Riksdagen answered with document %(got)s, not %(wanted)s. "
                "Nothing was stored.",
                got=document.get("dok_id") or source.env._("unknown"),
                wanted=doc_id,
            )
        )

    valid_from = source.valid_from
    if not valid_from and document.get("datum"):
        valid_from = fields.Date.to_date(document["datum"][:10])

    source.write(
        {
            "attachment_ids": [
                (
                    4,
                    source._store_attachment(
                        doc_id + ".text", text_content, "text/plain"
                    ),
                ),
                (4, source._store_attachment(doc_id + ".xml", xml_content, "text/xml")),
            ],
            "fetched_at": fields.Datetime.now(),
            "checksum": _checksum(text_content),
            "publisher": source.publisher or document.get("organ") or False,
            "publication_ref": source.publication_ref
            or (document.get("titel") or False),
            "note": document.get("subtitel") or source.note,
        }
    )
    return {
        "doc_id": doc_id,
        "text": text,
        "xml": xml_content,
        "designation": doc_id_to_sfs(doc_id),
        "department": document.get("organ"),
        "date": document.get("datum"),
        "title": document.get("titel"),
        "amended_to": document.get("subtitel"),
        "provisions": parse_provisions(text, valid_from),
    }


def compare(source, provisions):
    """Report what a sync would change, without changing anything.

    Provisions are identified by (chapter, section, section_suffix,
    valid_from) — the same key as the database constraint — because one
    provision number can exist twice with different validity periods.
    """
    source.ensure_one()
    stored = {
        (p.chapter, p.section, p.section_suffix or "", p.valid_from): p
        for p in source.provision_ids
    }
    report = {"added": [], "changed": [], "removed": [], "unchanged": 0}
    seen = set()
    for parsed in provisions:
        key = (
            parsed["chapter"],
            parsed["section"],
            parsed["section_suffix"],
            fields.Date.to_date(parsed["valid_from"])
            if parsed["valid_from"]
            else False,
        )
        seen.add(key)
        existing = stored.get(key)
        if not existing:
            report["added"].append(parsed)
            continue
        valid_to = (
            fields.Date.to_date(parsed["valid_to"]) if parsed["valid_to"] else False
        )
        if (
            normalize(existing.text or "") != normalize(parsed["text"])
            or existing.valid_to != valid_to
            or (existing.heading or False) != (parsed["heading"] or False)
            or (existing.raw_marker or "") != parsed["raw_marker"]
        ):
            report["changed"].append((existing, parsed))
        else:
            report["unchanged"] += 1
    for key, existing in stored.items():
        if key not in seen:
            report["removed"].append(existing)
    return report


def apply_report(source, report):
    """Write the provisions of a report. Returns counts written."""
    Provision = source.env["gdpr.law.provision"]
    written = 0
    for parsed in report["added"]:
        Provision.create(Provision._values_from_parsed(source, parsed))
        written += 1
    for existing, parsed in report["changed"]:
        existing.write(Provision._values_from_parsed(source, parsed, for_write=True))
        written += 1
    for existing in report["removed"]:
        existing.unlink()
        written += 1
    return written
