# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Business type templates: a catalogue of processing activities.

A template is NOT a catalogue of laws. `law_packages` answers "which laws apply
to a restaurant?"; a template answers "which personal data does a restaurant
process, and why may it?". Only the second question produces an Article 30
inventory.

A row is a reviewable statement: WHY this processing happens in this business
type, WHICH article the basis rests on, HOW LONG the data is kept and WHICH
restriction method applies. Nothing here is applied automatically — the wizard
creates drafts from rows the officer has ticked and confirmed.
"""

import logging

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

# Same keys as law_packages.BUSINESS_TYPES, plus the two types that have no law
# package. Kept as a Selection rather than a Many2one to bpm.law.package so this
# module installs without odoo-management-system.
BUSINESS_TYPES = [
    ("it_operations", "IT Operations / IT-drift"),
    ("consulting", "Consulting Firm / Konsultbyra"),
    ("restaurant", "Restaurant / Restaurang"),
    ("construction", "Construction / Bygg och anlaggning"),
    ("workshop", "Workshop / Verkstad"),
    ("accounting", "Accounting Firm / Redovisningsbyra"),
    ("insurance", "Insurance Broker / Investment Advice"),
    ("law_firm", "Law Firm / Advokatbyra"),
    ("manufacturing", "Manufacturing / Tillverkning"),
    ("retail", "Retail Store / Butik"),
    ("webshop", "Web Shop / E-handel"),
    ("elevator", "Elevator / Hissforetag"),
]

SIZE_CATEGORIES = [
    ("micro", "Micro (0-4 employees)"),
    ("small", "Small (5-49 employees)"),
    ("medium", "Medium (50-249 employees)"),
    ("large", "Large (250+ employees)"),
]

# GDPR Chapter V. The tool is what makes the transfer lawful — not a boolean
# "we transfer" flag.
TRANSFER_TOOLS = [
    ("none", "No transfer / not acceptable"),
    ("adequacy", "Adequacy decision (Art. 45)"),
    ("scc", "Standard contractual clauses (Art. 46.2 c)"),
    ("bcr", "Binding corporate rules (Art. 47)"),
    ("derogation", "Derogation (Art. 49)"),
]


class GdprInventoryTemplate(models.Model):
    """A pre-configured set of processing activities for a business type."""

    _name = "gdpr.inventory.template"
    _description = "GDPR Inventory Template"
    _order = "business_type, name"

    name = fields.Char(string="Name", required=True, translate=True)
    description = fields.Text(
        string="Description",
        translate=True,
        help="What this business type does with personal data.",
    )
    business_type = fields.Selection(
        BUSINESS_TYPES,
        string="Business Type",
        required=True,
        help="Primary business type this template targets.",
    )
    size_category = fields.Selection(
        SIZE_CATEGORIES,
        string="Recommended For",
        help="Company size this template is most relevant for. Guidance only — "
             "filtering happens on the row's min_employees.",
    )
    active = fields.Boolean(default=True)

    line_ids = fields.One2many(
        "gdpr.inventory.template.line", "template_id", string="Processing Activities",
    )
    law_count = fields.Integer(
        compute="_compute_law_count", string="Number of Activities",
    )

    # ── Optional bridge to law_packages ─────────────────────
    law_package_id = fields.Integer(
        string="Law Package Id",
        compute="_compute_law_package",
        help="Id of the bpm.law.package with the same business type, when "
             "odoo-management-system is installed. A reference, not a dependency.",
    )
    law_package_name = fields.Char(
        string="Law Package",
        compute="_compute_law_package",
    )

    @api.depends("line_ids")
    def _compute_law_count(self):
        for rec in self:
            rec.law_count = len(rec.line_ids)

    @api.depends("business_type")
    def _compute_law_package(self):
        """Look up the matching law package, only if that model exists.

        A hard Many2one or a hard depends would drag mgmtsystem_law and
        document_law into every GDPR installation. A customer who only wants
        GDPR must not need the management system.
        """
        Package = self.env.get("bpm.law.package")
        for rec in self:
            package = None
            if Package is not None and rec.business_type:
                package = Package.search(
                    [("business_type", "=", rec.business_type)], limit=1)
            rec.law_package_id = package.id if package else 0
            rec.law_package_name = package.name if package else False

    def action_open_law_package(self):
        """Open the matching law package, or explain why there is none."""
        self.ensure_one()
        package_id = self.law_package_id
        if not package_id:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": self.law_package_name or _("Law Package"),
            "res_model": "bpm.law.package",
            "res_id": package_id,
            "view_mode": "form",
            "target": "current",
        }


class GdprInventoryTemplateLine(models.Model):
    """One processing activity within a template.

    Carries exactly the fields that gdpr.inventory needs, so that applying a
    line yields a record that can be saved without manual completion.
    """

    _name = "gdpr.inventory.template.line"
    _description = "GDPR Inventory Template Line"
    _order = "template_id, sequence, name"

    template_id = fields.Many2one(
        "gdpr.inventory.template", string="Template",
        required=True, ondelete="cascade",
    )
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    name = fields.Char(string="Processing Activity", required=True, translate=True)
    purpose_limitation = fields.Text(
        string="Purpose Limitation", required=True, translate=True,
        help="Why this processing is performed. Article 5.1(b).",
    )
    relevance_note = fields.Text(
        string="Why This Applies Here", translate=True,
        help="Why this processing occurs in this business type. Read by the "
             "officer before applying the row — a template row that cannot "
             "explain itself is a row that should not be applied.",
    )

    # ── Legal basis ─────────────────────────────────────────
    lawsection_id = fields.Many2one(
        "gdpr.lawsection", string="Legal Basis", required=True,
        help="One of the six grounds shipped by gdpr_inventory.",
    )
    article_ref = fields.Char(
        string="Article Reference", required=True,
        help="Canonical citation into the law corpus, e.g. '6.1(f)'. Must match "
             "the chosen basis.",
    )
    national_law_ref = fields.Char(
        string="Swedish Provision",
        help="The SFS 2018:218 provision that qualifies the basis, where one "
             "does. Empty when Swedish law does not restrict the ground.",
    )
    legal_source_ref = fields.Char(
        string="Bearing Statute",
        help="The statute that makes this processing required or permitted, "
             "e.g. '1999:1078' for bookkeeping or '2017:630' for money "
             "laundering. Not the GDPR basis — the law that says the "
             "processing must happen. Cited here so the citation can be "
             "verified against the register instead of living in prose.",
    )

    # ── Article 30 dimensions ───────────────────────────────
    category_id = fields.Many2one("gdpr.category", string="Category", required=True)
    role = fields.Selection(
        [("controller", "Controller"), ("processor", "Processor")],
        string="Our Role", default="controller", required=True,
        help="A bookkeeping firm processes on behalf of its client: processor. "
             "That changes what the inventory may say.",
    )
    data_subject_ids = fields.Many2many(
        "gdpr.subject", string="Data Subjects",
        relation="gdpr_template_line_subject_rel",
        column1="line_id", column2="subject_id",
    )
    data_type_ids = fields.Many2many(
        "gdpr.data_type", string="Data Types",
        relation="gdpr_template_line_datatype_rel",
        column1="line_id", column2="datatype_id",
    )
    recipient_category_ids = fields.Many2many(
        "gdpr.recipient_category", string="Recipient Categories",
        relation="gdpr_template_line_recipient_rel",
        column1="line_id", column2="recipient_id",
    )
    retention_months = fields.Integer(
        string="Retention (Months)", required=True,
        help="How long the data may be stored, counted from the record's "
             "reference date. A start point — editable per row in the wizard.",
    )
    restrict_method_id = fields.Many2one(
        "gdpr.restrict_method", string="Restriction Method", required=True,
    )
    security_note = fields.Text(
        string="Security Measures", translate=True,
        help="Technical and organisational measures. Article 32.",
    )

    # ── Third-country transfers (Art. 44-49) ────────────────
    transfer_tool = fields.Selection(
        TRANSFER_TOOLS, string="Transfer Mechanism", default="none", required=True,
        help="Which Chapter V mechanism makes the transfer lawful. 'No transfer "
             "or not acceptable' is a real answer: some processing may not be "
             "transferred at all.",
    )
    third_country_ids = fields.Many2many(
        "res.country", string="Third Countries",
        relation="gdpr_template_line_country_rel",
        column1="line_id", column2="country_id",
    )
    transfer_tia_required = fields.Boolean(
        string="Transfer Impact Assessment Required",
        help="Required for a transfer to a country without an adequacy decision. "
             "Adequacy-based transfers need no TIA.",
    )
    transfer_supplementary_measures = fields.Text(
        string="Supplementary Measures", translate=True,
        help="What makes the transfer acceptable: encryption with keys held in "
             "the EEA, pseudonymisation, customer-specific keys, a contractual "
             "clause on authority requests.",
    )
    transfer_note = fields.Text(
        string="Transfer Note", translate=True,
        help="Why this mechanism, and what happens if it falls. Names the "
             "decision or act it relies on — never a named supplier, whose "
             "certification changes.",
    )

    # ── Size filtering ──────────────────────────────────────
    min_employees = fields.Integer(
        string="Min Employees",
        help="The requirement applies from this headcount. Used by the wizard to "
             "hide rows a small company is not subject to.",
    )

    # No document_law_id: a Many2one to a model from an optional module leaves
    # a dangling reference and a registry warning on every load. The law record
    # is reached through the law package (D3), which is a string lookup, not a
    # field. Keep it that way.


    # ── Constraints ─────────────────────────────────────────
    @api.constrains("retention_months", "active")
    def _check_retention_months(self):
        for rec in self:
            if rec.active and rec.retention_months <= 0:
                raise ValidationError(_(
                    "Line '%s' must state a retention period greater than zero. "
                    "Storage limitation is not optional (Article 5.1(e)).",
                ) % rec.name)

    @api.constrains("article_ref", "lawsection_id")
    def _check_article_ref_matches_basis(self):
        for rec in self:
            if not (rec.article_ref and rec.lawsection_id):
                continue
            if rec.article_ref.strip() != (rec.lawsection_id.article_ref or "").strip():
                raise ValidationError(_(
                    "Line '%(line)s' cites article %(cited)s but its legal basis "
                    "'%(basis)s' rests on %(actual)s. A row that names two "
                    "different provisions cannot be audited.",
                ) % {
                    "line": rec.name,
                    "cited": rec.article_ref,
                    "basis": rec.lawsection_id.name,
                    "actual": rec.lawsection_id.article_ref,
                })

    @api.constrains("transfer_tool", "third_country_ids")
    def _check_transfer_has_country(self):
        for rec in self:
            if rec.transfer_tool != "none" and not rec.third_country_ids:
                raise ValidationError(_(
                    "Line '%(line)s' states the transfer mechanism '%(tool)s' but "
                    "names no third country. Article 30.1(e) requires the "
                    "countries to be recorded.",
                ) % {
                    "line": rec.name,
                    "tool": dict(TRANSFER_TOOLS).get(rec.transfer_tool, rec.transfer_tool),
                })

    @api.constrains("transfer_tia_required", "transfer_supplementary_measures")
    def _check_tia_has_measures(self):
        for rec in self:
            if rec.transfer_tia_required and not (rec.transfer_supplementary_measures or "").strip():
                raise ValidationError(_(
                    "Line '%s' requires a transfer impact assessment but names no "
                    "supplementary measures. An assessment with nothing to assess "
                    "is not an assessment.",
                ) % rec.name)
