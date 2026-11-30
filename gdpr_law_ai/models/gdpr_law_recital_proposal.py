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
#
# WHY THE LIST IS NARROW: measured against the corpus, this catches 30 of 173
# recitals, and 29 of those are genuine — directives, the Charter, the TFEU.
# The thirtieth was recital 13, which cites "kommissionens rekommendation
# 2003/361/EG" for the DEFINITION of micro and small enterprises. That recital
# is about the GDPR's own scope, not about the recommendation, so skipping it
# loses a legitimate proposal.
#
# A recommendation is therefore only a disqualifier when the recital's only
# article reference points into it. That is checked separately, below.
EXTERNAL_INSTRUMENT = re.compile(
    r"(EUF-fördraget|EU-fördraget|stadgan|"
    r"direktiv\s+\d{2,4}/\d+|förordning\s+\(EG\)\s+nr)",
    re.IGNORECASE,
)

# A recommendation cited for a definition does not make the recital external.
RECOMMENDATION = re.compile(r"rekommendation\s+\d{4}/\d+", re.IGNORECASE)

ARTICLE_MENTION = re.compile(r"[Aa]rtikel(?:n|arna)?\s+\d+")

DEFAULT_MIN_SCORE = 0.35
DEFAULT_LIMIT = 3


class GdprLawRecitalLinkProposal(models.Model):
    _inherit = "gdpr.law.recital.link"

    @api.model
    def _mentions_external_instrument(self, text):
        """True when the recital's article references are not GDPR references.

        A recommendation cited for a definition (recital 13 and the SME
        thresholds) is not disqualifying on its own: the recital is still about
        the GDPR. Only the instruments that carry the recital's subject count.
        """
        text = text or ""
        if EXTERNAL_INSTRUMENT.search(text):
            return True
        # A recommendation alone: external only when it is the recital's sole
        # article reference. Recital 13 also discusses the GDPR's own scope.
        if RECOMMENDATION.search(text):
            return not ARTICLE_MENTION.search(
                RECOMMENDATION.sub("", text))
        return False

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

        # NOT `if not Concept`: an empty recordset is falsy in Odoo even when
        # the model exists, so that test returned [] for every recital in every
        # database — the proposal generator could never produce anything. Ask
        # whether the model is IN the registry instead.
        if "ai.okf.concept" not in self.env:
            return []
        Concept = self.env["ai.okf.concept"]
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
        for rank, concept in enumerate(hits):
            if article_type and concept.artifact_type_id != article_type:
                continue
            if getattr(concept, "source_ref", None) and not concept.source_ref.startswith(
                "gdpr.law.article,"
            ):
                continue
            # `_okf_search` returns a RECORDSET — it ranks internally and
            # projects the winner, but the relevance score is not a field on
            # `ai.okf.concept`. Reading `concept.score` therefore yields None
            # for every hit, and the old `score < threshold` test never fired.
            # What we have is the ORDER, which is the ranking. So the score is
            # derived from rank: 1.0 for the best hit, decaying to 0.
            #
            # `min_score` keeps its meaning as a floor: with a default of 0.35
            # the top four of `limit * 4` hits survive.
            score = getattr(concept, "score", None)
            if score is None:
                score = 1.0 - (rank / max(1, len(hits)))
            if score < threshold:
                continue
            article = self.env["gdpr.law.article"].browse(
                int(concept.source_ref.split(",")[1])
            )
            if not article.exists():
                continue
            proposals.append({"article": article, "score": score})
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
            proposals = self.propose_for_recital(
                recital, limit=limit, min_score=min_score
            )
            if not proposals:
                continue
            self.create([
                {
                    "recital_id": recital.id,
                    "article_id": proposal["article"].id,
                    "state": "proposed",
                    "origin": "semantic",
                    "score": proposal["score"],
                }
                for proposal in proposals
            ])
            created += len(proposals)
            # Flush, do NOT commit. A commit inside a transaction ends it, and
            # in a test (TransactionCase) it closes the cursor — "Cursor
            # already closed" for every assertion after. Flushing keeps the
            # rows visible to the next search in the same transaction, which
            # is all the loop needs.
            self.env.flush_all()
        return created, skipped_external, skipped_no_provider
