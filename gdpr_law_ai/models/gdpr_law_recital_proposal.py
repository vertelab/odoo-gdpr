# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Propose recital → article links. Never confirm one.

WHY THIS EXISTS AND WHY IT PROPOSES: measurement against the corpus (2026-11-28)
showed that NO recital cites a GDPR article. There are 20 occurrences of
`artikel N` across 13 recitals, and every one points at an external
instrument — the TFEU, the Charter, directive 95/46/EC. Recital 165 contains
the literal string "artikel 17" but the sentence is about the TFEU article on
the status of churches.

A naive matcher would therefore produce ~15 wrong links, 8 of which land on
real GDPR article numbers. That is a false citation in an audit document.

So the bridge proposes and a human confirms (design D7). The proposal is made
by semantic similarity over the OKF index, which is what the index is for:
finding a provision by what it says, not by what number it mentions.

The generator is deliberately conservative about what it proposes: a recital
that mentions an external instrument is skipped entirely, because its apparent
subject is that instrument and not the GDPR.
"""

import logging
import re

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)

# A recital that names one of these is talking about another instrument.
EXTERNAL_INSTRUMENT = re.compile(
    r"(EUF-fördraget|EU-fördraget|stadgan|"
    r"direktiv\s+\d{2,4}/\d+|förordning\s+\(EG\)\s+nr|"
    r"rekommendation\s+\d{4}/\d+)",
    re.IGNORECASE,
)

ARTICLE_MENTION = re.compile(r"[Aa]rtikel(?:n|arna)?\s+\d+")

DEFAULT_MIN_SCORE = 0.35
DEFAULT_LIMIT = 3


class GdprLawRecitalLinkProposal(models.Model):
    _inherit = "gdpr.law.recital.link"

    @api.model
    def _mentions_external_instrument(self, text):
        """True when the recital's article references are not GDPR references."""
        return bool(EXTERNAL_INSTRUMENT.search(text or ""))

    @api.model
    def propose_for_recital(self, recital, limit=DEFAULT_LIMIT, min_score=None):
        """Return candidate articles for one recital, without writing anything.

        Returns a list of dicts {article, score}. Empty when the recital talks
        about another instrument, or when no embedding provider is configured —
        the caller must be able to tell "no candidates" from "no index".
        """
        recital.ensure_one()
        if self._mentions_external_instrument(recital.text):
            return []

        Concept = self.env["ai.okf.concept"]
        if not Concept:
            return []
        provider = self.env["ai.provider"]._embedding_provider()
        if not provider:
            _logger.info(
                "no embedding provider configured — cannot propose links for "
                "recital %s",
                recital.recital_no,
            )
            return []

        hits = Concept._okf_search(
            query=recital.text[:2000],
            limit=limit * 4,
            semantic=True,
        )
        article_type = self.env.ref(
            "gdpr_law_ai.artifact_type_gdpr_law_article",
            raise_if_not_found=False,
        )
        threshold = DEFAULT_MIN_SCORE if min_score is None else min_score
        proposals = []
        for concept in hits:
            if article_type and concept.artifact_type_id != article_type:
                continue
            if getattr(concept, "source_ref", None) and not concept.source_ref.startswith(
                "gdpr.law.article,"
            ):
                continue
            score = getattr(concept, "score", None) or getattr(
                concept, "similarity", 0.0
            )
            if score is not None and score < threshold:
                continue
            article = self.env["gdpr.law.article"].browse(
                int(concept.source_ref.split(",")[1])
            )
            if not article.exists():
                continue
            proposals.append({"article": article, "score": score or 0.0})
        return proposals[:limit]

    @api.model
    def propose_all(self, limit=DEFAULT_LIMIT, min_score=None):
        """Create `proposed` links for every recital that has no link yet.

        Never overwrites a confirmed link, never confirms anything. Returns
        (created, skipped_external, skipped_no_provider).
        """
        created = 0
        skipped_external = 0
        skipped_no_provider = 0
        provider = self.env["ai.provider"]._embedding_provider()
        for recital in self.env["gdpr.law.recital"].search([]):
            if recital.link_ids:
                continue
            if self._mentions_external_instrument(recital.text):
                skipped_external += 1
                continue
            if not provider:
                skipped_no_provider += 1
                continue
            for proposal in self.propose_for_recital(
                recital, limit=limit, min_score=min_score
            ):
                self.create(
                    {
                        "recital_id": recital.id,
                        "article_id": proposal["article"].id,
                        "state": "proposed",
                        "origin": "semantic",
                        "score": proposal["score"],
                    }
                )
                created += 1
        return created, skipped_external, skipped_no_provider
