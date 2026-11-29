# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Review the AI configuration from a GDPR perspective.

WHY A REVIEW AND NOT A FIX: choosing an LLM and a coworker IS a processing
activity — which provider sees what, and under which agreement. A module that
silently reconfigured the AI stack to make itself pass would be worse than no
module: it would move the problem out of sight instead of onto a page someone
reads.

READ-ONLY IS THE CONTRACT. Nothing here writes to `ai.provider`, `ai.model`,
`ai.coworker` or `ai.agent`. The test `test_review_changes_nothing` asserts it.

WHAT IS FLAGGED, and why each one matters:

  - a provider with a base_url outside the EEA and no processor agreement
    (Art. 28 + Art. 44: a transfer needs a mechanism, and a processor needs a
    contract)
  - a coworker whose model can read a personal-data model (Art. 5.1(f):
    integrity — who can reach the data)
  - an agent whose tools reach personal data (Art. 32)
  - the combination: agent + tool + personal-data model. Each alone is a
    question; together they are an answer nobody wrote down.
"""

import logging
from urllib.parse import urlparse

from odoo import _, api, fields, models

_logger = logging.getLogger(__name__)

# The EEA plus the countries the Commission has found adequate. Deliberately a
# short list with a comment: a hard-coded list of adequacy decisions goes stale,
# and a stale list that says "adequate" is worse than one that says "check".
EEA_TLDS = (".eu", ".se", ".no", ".is", ".li", ".de", ".fr", ".nl", ".fi",
            ".dk", ".ie", ".at", ".be", ".es", ".it", ".pl", ".pt", ".cz",
            ".gr", ".hu", ".ro", ".sk", ".si", ".bg", ".hr", ".ee", ".lv",
            ".lt", ".lu", ".mt", ".cy")

FINDING_TYPES = [
    ("transfer_no_safeguard", "Transfer without a mechanism"),
    ("no_processor_agreement", "No processor agreement"),
    ("coworker_reads_personal_data", "Coworker can read personal data"),
    ("agent_tool_reaches_personal_data", "Agent tool reaches personal data"),
    ("personal_data_indexed", "Personal data is OKF-indexed"),
    ("unreviewed", "Not reviewed"),
]


class GdprAiReview(models.Model):
    _name = "gdpr.ai.review"
    _description = "GDPR review of the AI configuration"
    _order = "review_date desc, id desc"
    _inherit = ["mail.thread"]

    name = fields.Char(
        string="Review", required=True, default=lambda self: _("AI review")
    )
    review_date = fields.Datetime(default=fields.Datetime.now, required=True)
    reviewer_id = fields.Many2one("res.users", default=lambda self: self.env.user)
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Reviewed")], default="draft", required=True
    )
    finding_ids = fields.One2many("gdpr.ai.review.finding", "review_id")
    finding_count = fields.Integer(compute="_compute_finding_count")
    note = fields.Text()

    @api.depends("finding_ids")
    def _compute_finding_count(self):
        for review in self:
            review.finding_count = len(review.finding_ids)

    # ── the review itself ────────────────────────────────────────────

    def action_run(self):
        """Build the findings. Read-only against the AI models."""
        self.ensure_one()
        self.finding_ids.unlink()
        findings = []
        findings += self._review_providers()
        findings += self._review_coworkers()
        findings += self._review_agents()
        findings += self._review_indexing()
        for values in findings:
            values["review_id"] = self.id
        if findings:
            self.env["gdpr.ai.review.finding"].create(findings)
        self.write({"review_date": fields.Datetime.now(), "state": "draft"})
        return True

    def _is_outside_eea(self, url):
        """A base_url with no host, or a host outside the EEA list."""
        if not url:
            return False
        host = urlparse(url if "//" in url else "//" + url).hostname or ""
        if not host:
            return False
        return not host.endswith(EEA_TLDS)

    def _review_providers(self):
        findings = []
        Provider = self.env["ai.provider"]
        for provider in Provider.search([]):
            if not provider.active:
                continue
            outside = self._is_outside_eea(provider.base_url)
            has_agreement = bool(
                getattr(provider, "processor_agreement", False)
                or getattr(provider, "dpa_signed", False)
            )
            if outside and not has_agreement:
                findings.append(
                    {
                        "finding_type": "transfer_no_safeguard",
                        "severity": "high",
                        "subject": "%s,%s" % (provider._name, provider.id),
                        "detail": _(
                            "Provider '%(name)s' uses %(url)s, outside the EEA, "
                            "and no processor agreement is recorded. A transfer "
                            "needs a Chapter V mechanism (Art. 44) and a "
                            "processor needs a contract (Art. 28).",
                            name=provider.name,
                            url=provider.base_url or _("an unstated endpoint"),
                        ),
                    }
                )
            elif outside:
                findings.append(
                    {
                        "finding_type": "transfer_no_safeguard",
                        "severity": "medium",
                        "subject": "%s,%s" % (provider._name, provider.id),
                        "detail": _(
                            "Provider '%(name)s' is outside the EEA. An "
                            "agreement is recorded — verify that the transfer "
                            "mechanism itself is (SCC, adequacy, BCR).",
                            name=provider.name,
                        ),
                    }
                )
            elif not has_agreement:
                findings.append(
                    {
                        "finding_type": "no_processor_agreement",
                        "severity": "medium",
                        "subject": "%s,%s" % (provider._name, provider.id),
                        "detail": _(
                            "Provider '%(name)s' has no processor agreement "
                            "recorded. Art. 28 requires one whenever a "
                            "processor handles personal data.",
                            name=provider.name,
                        ),
                    }
                )
        return findings

    def _review_coworkers(self):
        """A coworker whose model can read a personal-data model."""
        findings = []
        personal_models = self._personal_data_models()
        if not personal_models:
            return findings
        Coworker = self.env["ai.coworker"]
        for coworker in Coworker.search([]):
            models_reachable = self._coworker_models(coworker)
            hit = models_reachable & personal_models
            if hit:
                findings.append(
                    {
                        "finding_type": "coworker_reads_personal_data",
                        "severity": "high",
                        "subject": "%s,%s" % (coworker._name, coworker.id),
                        "detail": _(
                            "Coworker '%(name)s' can read %(models)s, which the "
                            "GDPR register designates as holding personal data. "
                            "Art. 5.1(f) asks who can reach the data, not only "
                            "whether it is stored.",
                            name=coworker.name,
                            models=", ".join(sorted(hit)),
                        ),
                    }
                )
        return findings

    def _review_agents(self):
        findings = []
        personal_models = self._personal_data_models()
        if not personal_models:
            return findings
        Agent = self.env["ai.agent"]
        for agent in Agent.search([]):
            tools = agent.tool_ids
            if not tools:
                continue
            reaches = self._tools_reaching_personal_data(tools, personal_models)
            if reaches:
                findings.append(
                    {
                        "finding_type": "agent_tool_reaches_personal_data",
                        "severity": "high",
                        "subject": "%s,%s" % (agent._name, agent.id),
                        "detail": _(
                            "Agent '%(name)s' has tools (%(tools)s) that reach "
                            "%(models)s. Each alone is a question; together "
                            "they are an answer nobody wrote down (Art. 32).",
                            name=agent.name,
                            tools=", ".join(sorted(reaches["tools"])),
                            models=", ".join(sorted(reaches["models"])),
                        ),
                    }
                )
        return findings

    def _review_indexing(self):
        """The inventory is indexed; the people in it must not be."""
        findings = []
        Concept = self.env.get("ai.okf.concept")
        if Concept is None:
            return findings
        personal = Concept.sudo().search([("personal_data", "=", True)], limit=1)
        if personal:
            findings.append(
                {
                    "finding_type": "personal_data_indexed",
                    "severity": "high",
                    "subject": "%s,%s" % (personal._name, personal.id),
                    "detail": _(
                        "At least one OKF concept is flagged as personal data "
                        "(%(ref)s). Personal data in the index requires the "
                        "cascade deletion to be in place — otherwise the "
                        "concept outlives the record it mirrors (Art. 17).",
                        ref=personal.source_ref or "?",
                    ),
                }
            )
        return findings

    # ── helpers ──────────────────────────────────────────────────────

    def _personal_data_models(self):
        """Model names the GDPR register designates as holding personal data.

        Read from the inventory rather than guessed: a model a customer has
        inventoried is a model that holds personal data in that installation.
        """
        Inventory = self.env["gdpr.inventory"]
        if "inventory_model" not in Inventory._fields:
            return set()
        return {
            inventory.inventory_model.model
            for inventory in Inventory.search([])
            if inventory.inventory_model
        }

    def _coworker_models(self, coworker):
        """The models a coworker's assistant can reach.

        The coworker carries a model; the tools carry the reach. Both are
        collected because a coworker with no tools still reads through its
        model.
        """
        names = set()
        model = getattr(coworker, "model_id", False)
        if model and getattr(model, "model", False):
            names.add(model.model)
        for tool in getattr(coworker, "tool_ids", []):
            names |= self._tool_models(tool)
        return names

    def _tools_reaching_personal_data(self, tools, personal_models):
        hit_tools = set()
        hit_models = set()
        for tool in tools:
            touched = self._tool_models(tool) & personal_models
            if touched:
                hit_tools.add(tool.name or str(tool.id))
                hit_models |= touched
        return {"tools": hit_tools, "models": hit_models} if hit_tools else {}

    def _tool_models(self, tool):
        """Model names a tool's code mentions.

        A coarse read of the tool's source for `env['model']` patterns. It is
        a review aid, not a security control: a tool that builds a model name
        at runtime will not be caught, and the finding says so by being a
        finding rather than a verdict.
        """
        code = getattr(tool, "code", "") or ""
        names = set()
        marker = "env["
        index = code.find(marker)
        while index >= 0:
            quote = code[index + len(marker) : index + len(marker) + 1]
            if quote in ("'", '"'):
                end = code.find(quote, index + len(marker) + 1)
                if end > 0:
                    names.add(code[index + len(marker) + 1 : end])
            index = code.find(marker, index + 1)
        return names


class GdprAiReviewFinding(models.Model):
    _name = "gdpr.ai.review.finding"
    _description = "A finding from a GDPR review of the AI configuration"
    _order = "review_id, severity desc, id"

    review_id = fields.Many2one(
        "gdpr.ai.review", required=True, ondelete="cascade", index=True
    )
    finding_type = fields.Selection(FINDING_TYPES, required=True)
    severity = fields.Selection(
        [("high", "High"), ("medium", "Medium"), ("low", "Low")],
        default="medium",
        required=True,
    )
    subject = fields.Char(
        help="The record the finding is about, as 'model,id'.",
    )
    detail = fields.Text(required=True)
    acknowledged = fields.Boolean(
        help="A finding is a question, not a verdict. Ticking this says a human "
             "has read it and decided — it does not say the finding was wrong.",
    )
