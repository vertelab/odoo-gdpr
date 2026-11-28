# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""gdpr.law.article — OKF-indexable, and the agent attachment it carries.

WHY: a provision of Regulation (EU) 2016/679 IS knowledge. The corpus is
structured data that nothing can read by meaning: `gdpr.law.article` can be
found by its number, but "which article says we must delete the data when it
is no longer needed" is a query only an index can answer. This bridge makes
each article an OKF concept, so it is found by what it says and not only by
its number (design D5 — the pattern is borrowed from `document_law_ai`, which
solves the same problem for the Swedish statutes).

MODEL CHOICE: the article, not the paragraph and not the source. An article
is the unit a citation names ("artikel 17"), and it owns the text of its
paragraphs and points through `paragraph_ids`. Indexing each paragraph would
produce ~400 concepts that each say a fragment — and a search for a right
would return a point without the sentence that introduces it.

The model owns its SOURCES; `ai.okf.mixin` owns the fields and the flag.

AGENT ATTACHMENT: `_ensure_agent_attachment()` lives here rather than in a
model file of its own because this is the file the bridge's data owns;
`data/gdpr_law_agent.xml` calls it through a `<function>` placed outside any
noupdate block. It writes nothing to `ai_agent_core` — the same principle
`document_law_ai` settled (design D5).
"""

import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

AGENT_XMLID = 'gdpr_law_ai.agent_gdpr_specialist'
COWORKER_XMLID = 'ai_agent_core.coworker_default_assistent'


class GdprLawArticle(models.Model):
    _name = 'gdpr.law.article'
    _inherit = ['gdpr.law.article', 'ai.okf.mixin']

    # OKF tags: own relation table (a many2many cannot live on an abstract
    # mixin — it would give every inheriting model the same table).
    okf_tags = fields.Many2many(
        'ai.okf.tag', 'gdpr_law_article_okf_tag_rel', 'res_id', 'tag_id',
        string='OKF Tags')

    # ── Sources ────────────────────────────────────────────────────────
    #
    # `okf_body`  overridden below: the article's text is not a field on
    #             this model, it is the text of its paragraphs and points.
    # `okf_tags`  generic: no tag source exists on an article — the list
    #             comes back empty, not wrong.
    # `okf_links` generic: `source_id` points at gdpr.law.source, which
    #             carries no mixin, so there is nothing to link to yet.

    def _okf_artifact_type(self):
        """The bridge's own type (okf-mixin D12)."""
        return 'gdpr_law_article'

    def _okf_body_source(self):
        """The article's content: number, heading, chapter and the text.

        WHY not the generic default: the generic reader collects HTML and
        Text fields on the model itself. An article has neither — its body
        is `heading` (a Char) plus the paragraphs and points it owns. The
        generic reader would therefore index an empty body, and the concept
        would never be written (an empty body keeps the dirty flag).

        The heading is part of the body on purpose: "Rätt till radering
        (rätten att bli glömd)" is how a person describes the provision they
        are asking about, and it is not repeated in the article's own text.
        """
        self.ensure_one()
        parts = ['Artikel %s — %s' % (self.article_no, self.heading or '')]
        if self.chapter:
            parts.append(self.chapter)
        body = self._law_article_text()
        if body:
            parts.append(body)
        return '\n\n'.join(part for part in parts if part)

    def _law_article_text(self):
        """The article's text, one numbered paragraph per line, points indented.

        Deterministic and free of markup: the corpus stores plain text, so
        this is a join, not a conversion. The form mirrors how the provision
        is cited (`6.1(f)`) — paragraph number, then point letter.
        """
        self.ensure_one()
        lines = []
        for paragraph in self.paragraph_ids:
            text = (paragraph.text or '').strip()
            if text:
                lines.append('%d. %s' % (paragraph.paragraph_no, text))
            for point in paragraph.point_ids:
                point_text = (point.text or '').strip()
                if point_text:
                    lines.append('   %s) %s' % (point.letter, point_text))
        return '\n'.join(lines)

    def _okf_summary_source(self):
        """The citation plus its heading IS the summary.

        Design D2 in `document_law_ai`: the identifier is deterministic and
        free. "Artikel 17 — Rätt till radering" is what a durable concept
        about that provision is titled, and no model is needed to know it.
        """
        self.ensure_one()
        return 'Artikel %s — %s' % (self.article_no, self.heading or '')

    def _okf_dirty_fields(self):
        """Fields whose change makes the OKF fields stale.

        `paragraph_ids` is included even though the paragraphs are separate
        records: adding or removing one through the article writes this
        field. Editing the text of an existing paragraph does not come
        through here — see the known limitation in the module README.
        """
        return {'article_no', 'heading', 'chapter', 'source_id',
                'valid_from', 'valid_to', 'paragraph_ids'}

    # ── Registration (okf-mixin D11) ───────────────────────────────────

    def _register_hook(self):
        """Register the model for dirty indexing.

        Registration, not overriding: `_okf_indexable_models()` is an
        `@api.model` on an abstract model (measured on luke18 2026-09-22).
        """
        res = super()._register_hook()
        self.env['ai.okf.mixin']._okf_register_indexable('gdpr.law.article')
        return res

    # ── Agent attachment (task 4.8) ────────────────────────────────────

    # `@api.model` + `records=None`, matching the house precedent
    # `ai_agent_core.ai.tool._ensure_builtin_tool_records` — the same
    # `<function ... eval="[obj()]"/>` call shape. `obj()` evaluates to an
    # empty recordset; `call_kw` passes it as a positional argument, so the
    # method must accept it (without `records` the call raises
    # "takes 1 positional argument but 2 were given").
    @api.model
    def _ensure_agent_attachment(self, records=None):
        """Attach the GDPR agent to Allmän assistent, additively.

        Called from `data/gdpr_law_agent.xml` with a `<function>` placed
        OUTSIDE any noupdate block, so it runs on install AND on upgrade. A
        `<function>` inside `noupdate="1"` runs on install only — the defect
        found and fixed in `knowledge_joplin_ai`.

        `records` receives the empty recordset that `eval="[obj()]"`
        evaluates to; it is unused — the method operates on the environment.

        Idempotent: membership is checked before writing, so repeated runs
        (every upgrade) add nothing. Tolerates a missing coworker:
        `ref(..., raise_if_not_found=False)` returns an empty recordset and
        the method returns early — a raising `ref()` would abort the
        install. Additive: a link row is created only when none exists, so
        the assistant's pre-existing agents survive.

        The attachment is a new `ai.coworker.agent` row, not a `(4, id)`
        write: `ai.coworker.agent_ids` is a **One2many** to
        `ai.coworker.agent`, so it cannot take `(4, id)`.
        """
        coworker = self.env.ref(COWORKER_XMLID, raise_if_not_found=False)
        if not coworker:
            _logger.info(
                'gdpr_law: coworker %s not found — GDPR agent created but not '
                'attached', COWORKER_XMLID)
            return

        agent = self.env.ref(AGENT_XMLID, raise_if_not_found=False)
        if not agent:
            _logger.info(
                'gdpr_law: agent %s not found — nothing to attach',
                AGENT_XMLID)
            return

        link = self.env['ai.coworker.agent'].search([
            ('coworker_id', '=', coworker.id),
            ('agent_id', '=', agent.id),
        ], limit=1)
        if link:
            return

        self.env['ai.coworker.agent'].create({
            'coworker_id': coworker.id,
            'agent_id': agent.id,
            'role': 'member',
            'sequence': 70,
        })
        _logger.info(
            'gdpr_law: attached GDPR agent %s to %s',
            agent.name, coworker.name)
