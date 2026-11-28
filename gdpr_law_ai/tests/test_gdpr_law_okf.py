# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
"""Tests for the OKF bridge and the law tools (tasks 4.1-4.8).

Two halves, tested separately:

  * the OKF bridge — mixin inheritance, sources, registration, artifact type
  * the agent capability — the skill, the three tools, the attachment

What matters is that the sources read the corpus correctly, that the tools
behave (bounded, honest about truncation, resolving a citation to one point,
refusing to guess the company), and that the attachment is additive and
survives an upgrade — not that the indexer's embedding works, which is
`ai_agent_core`'s contract and tested there.

The corpus is data XML loaded at install, so these tests read the seeded
articles rather than creating their own: an article without paragraphs would
not exercise the body source at all.
"""

import json
import os
import xml.etree.ElementTree as ET

from unittest.mock import patch

from odoo.tests import common, tagged

from odoo.addons.gdpr_law_ai.models.gdpr_law_okf import (
    AGENT_XMLID, COWORKER_XMLID)


@tagged('-at_install', 'post_install')
class TestGdprLawOkf(common.TransactionCase):
    """The bridge: mixin inheritance, sources, registration, artifact type."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Article = cls.env['gdpr.law.article']

    def _article(self, number):
        article = self.Article.search([('article_no', '=', number)], limit=1)
        self.assertTrue(article, 'article %s missing from the corpus' % number)
        return article

    # ── 4.1 the mixin is actually applied ─────────────────────────────

    def test_01_model_inherits_okf_mixin(self):
        """gdpr.law.article must carry the mixin, or nothing else works."""
        self.assertIn(
            'ai.okf.mixin', self.Article._inherit,
            'gdpr.law.article must inherit ai.okf.mixin')

    def test_02_okf_fields_exist(self):
        """The mixin's fields must be present on the model."""
        for fname in ('okf_body', 'okf_summary', 'okf_tags', 'okf_links',
                      'okf_dirty', 'okf_indexed_at'):
            self.assertIn(
                fname, self.Article._fields,
                '%s missing on gdpr.law.article' % fname)

    def test_03_okf_tags_relation_table_is_own(self):
        """The many2many must use this module's own relation table.

        A many2many on an abstract mixin would give every inheriting model
        the same table; each bridge declares its own.
        """
        field = self.Article._fields['okf_tags']
        self.assertEqual(field.relation, 'gdpr_law_article_okf_tag_rel')

    # ── sources ───────────────────────────────────────────────────────

    def test_04_artifact_type(self):
        """The bridge reports its own artifact type."""
        self.assertEqual(
            self._article(6)._okf_artifact_type(), 'gdpr_law_article')

    def test_05_body_source_contains_heading_and_article_text(self):
        """The body is the heading plus the text of paragraphs and points.

        The generic reader would find no HTML or Text field on the article
        and index an empty body — the concept would never be written.
        """
        body = self._article(6)._okf_body_source()
        self.assertIn('Artikel 6', body)
        self.assertIn('Laglig behandling av personuppgifter', body)
        # The operative text lives on the paragraphs and points.
        self.assertIn('6.1(f)'.replace('6.1(f)', 'f)'), body)
        self.assertIn('Behandlingen är nödvändig för ändamål som rör', body)

    def test_06_body_source_keeps_all_six_points_of_article_6_1(self):
        """A point list in a later paragraph must not leak into paragraph 1.

        The corpus segmentation is scoped per paragraph (design D3); the body
        source must preserve that, not flatten the article into one list.
        """
        body = self._article(6)._okf_body_source()
        paragraph_1 = body.split('2. ', 1)[0]
        for letter in ('a', 'b', 'c', 'd', 'e', 'f'):
            self.assertIn('%s) ' % letter, paragraph_1,
                          'point %s missing from paragraph 1' % letter)

    def test_07_summary_source_is_the_citation_and_heading(self):
        """The citation plus its heading IS the summary — free and stable."""
        summary = self._article(17)._okf_summary_source()
        self.assertTrue(summary.startswith('Artikel 17'))
        self.assertIn('Rätt till radering', summary)

    def test_08_dirty_fields_cover_what_changes_meaning(self):
        """The fields that change what the provision says."""
        dirty = self._article(6)._okf_dirty_fields()
        for fname in ('article_no', 'heading', 'chapter', 'paragraph_ids'):
            self.assertIn(fname, dirty, '%s should mark the article dirty' % fname)

    def test_09_create_flags_article_for_indexing(self):
        """A new article must be queued for indexing."""
        article = self.Article.create({
            'article_no': 100,
            'heading': 'Testartikel',
            'source_id': self._article(1).source_id.id,
        })
        self.assertTrue(
            article.okf_dirty, 'a new article should be flagged for indexing')

    # ── registration ──────────────────────────────────────────────────

    def test_10_model_is_registered_as_indexable(self):
        """The model must be in the indexer's list, or nothing is indexed."""
        models = self.env['ai.okf.mixin']._okf_indexable_models()
        self.assertIn('gdpr.law.article', models)

    # ── 4.2 artifact type record ──────────────────────────────────────

    def test_11_artifact_type_record_exists(self):
        """The data file's artifact type must be loadable and correct."""
        artifact = self.env.ref(
            'gdpr_law_ai.artifact_type_gdpr_law_article',
            raise_if_not_found=False)
        self.assertTrue(artifact, 'artifact type record missing')
        self.assertEqual(artifact.name, 'gdpr_law_article')
        self.assertEqual(artifact.kind, 'knowledge')
        self.assertEqual(artifact.bridge_module, 'gdpr_law_ai')
        self.assertEqual(artifact.model_id.model, 'gdpr.law.article')

    def test_12_artifact_type_states_that_it_is_not_personal_data(self):
        """The corpus is the regulation, not a record about a person."""
        artifact = self.env.ref('gdpr_law_ai.artifact_type_gdpr_law_article')
        self.assertIs(artifact.okf_contract.get('personal_data'), False)


@tagged('-at_install', 'post_install')
class TestGdprLawTools(common.TransactionCase):
    """The tools: search, get, interpret, and their failure modes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Tool = cls.env['ai.tool']
        cls.Article = cls.env['gdpr.law.article']

    def _tool(self, name):
        tool = self.Tool.search([('name', '=', name)], limit=1)
        self.assertTrue(tool, 'tool %s missing' % name)
        return tool

    def _call(self, name, kwargs):
        return json.loads(self._tool(name)._execute_tool(kwargs))

    # ── 4.3 search ────────────────────────────────────────────────────

    def test_13_search_finds_a_provision_by_what_it_says(self):
        """The capability's headline scenario: find article 17 by meaning."""
        out = self._call('gdpr_law_search',
                         {'query': 'radera personuppgifter'})
        numbers = [row['article_no'] for row in out['results']]
        self.assertIn(17, numbers)

    def test_14_search_narrows_by_article_number(self):
        out = self._call('gdpr_law_search', {'article_no': 30})
        self.assertEqual(out['count'], 1)
        self.assertEqual(out['results'][0]['article_no'], 30)
        self.assertIn('Register över behandling',
                      out['results'][0]['heading'])

    def test_15_search_reports_truncation(self):
        """A capped search must say so, or the agent assumes it saw all."""
        out = self._call('gdpr_law_search', {'limit': 3})
        self.assertTrue(out['truncated'])
        self.assertEqual(out['count'], 3)
        self.assertGreater(out['total_matches'], 3)
        self.assertIn('message', out)

    def test_16_search_reports_empty_plainly(self):
        """Nothing matching must be said plainly — no invented article."""
        out = self._call('gdpr_law_search', {'query': 'zzz-inget-zzz'})
        self.assertEqual(out['count'], 0)
        self.assertIn('message', out)

    # ── 4.4 get ───────────────────────────────────────────────────────

    def test_17_get_resolves_a_citation_to_one_point(self):
        """`6.1(f)` is one sentence, returned with its introducing paragraph."""
        out = self._call('gdpr_law_get', {'reference': '6.1(f)'})
        self.assertEqual(out['citation'], 'Artikel 6.1(f)')
        self.assertIn('f) Behandlingen är nödvändig för ändamål som rör',
                      out['text'])
        # The paragraph sentence that introduces the points comes with it.
        self.assertIn('1. Behandling är endast laglig', out['text'])

    def test_18_get_returns_text_not_html(self):
        out = self._call('gdpr_law_get', {'article_no': 1})
        self.assertIn('I denna förordning fastställs bestämmelser', out['text'])
        self.assertNotIn('<', out['text'])

    def test_19_get_reports_truncation_and_offers_the_remainder(self):
        out = self._call('gdpr_law_get', {'article_no': 30, 'max_chars': 100})
        self.assertTrue(out['truncated'])
        self.assertEqual(len(out['text']), 100)
        self.assertGreater(out['text_chars'], 100)
        self.assertIn('offset=100', out['message'])

        rest = self._call('gdpr_law_get',
                          {'article_no': 30, 'max_chars': 100, 'offset': 100})
        self.assertNotEqual(rest['text'], out['text'])

    def test_20_get_reports_the_source(self):
        """A citation must be provable: the source travels with the text."""
        out = self._call('gdpr_law_get', {'article_no': 6})
        self.assertEqual(out['source']['publisher'], 'Publications Office')
        self.assertEqual(out['source']['publication_ref'],
                         'EUT L 119/1, 4.5.2016')
        self.assertEqual(out['source']['celex'], '32016R0679')

    def test_21_get_errors_on_an_unresolvable_reference(self):
        out = self._call('gdpr_law_get', {'reference': '6.1(g)'})
        self.assertIn('error', out)
        self.assertFalse(out.get('retryable', True))

    def test_22_get_errors_on_a_missing_article(self):
        out = self._call('gdpr_law_get', {'article_no': 999})
        self.assertIn('error', out)
        self.assertFalse(out.get('retryable', True))

    def test_23_get_requires_a_paragraph_for_a_point(self):
        out = self._call('gdpr_law_get', {'article_no': 6, 'point': 'f'})
        self.assertIn('error', out)
        self.assertEqual(out['parameter'], 'point')

    # ── 4.5 interpret ─────────────────────────────────────────────────

    def test_24_interpret_returns_context_and_text_not_a_conclusion(self):
        """The tool returns context plus provision text; the agent decides."""
        out = self._call('gdpr_law_interpret', {'article_no': 30})
        self.assertEqual(out['company']['id'], self.env.company.id)
        self.assertIn('Register över behandling', out['law']['heading'])
        self.assertIn('company_context', out)
        self.assertIn('company_context_empty', out)
        # No verdict of any kind is part of the contract.
        self.assertNotIn('complies', json.dumps(out))
        self.assertNotIn('conclusion', json.dumps(out))

    def test_25_interpret_fails_without_a_company(self):
        """No company → an actionable error, never a guess."""
        tool = self._tool('gdpr_law_interpret')
        # Strip every resolution path: no session in context, no coworker in
        # context, and an empty env.company. `company` is a lazy_property
        # that caches on the instance, so assigning it on the env overrides
        # the lookup for this call only.
        env = self.env(context=dict(
            self.env.context,
            _ai_context_model=False,
            _ai_context_id=False,
            ai_coworker_id=False,
        ))
        env.company = self.env['res.company']
        out = json.loads(tool.with_env(env)._execute_tool(
            {'article_no': 30}))
        self.assertIn('error', out)
        self.assertIn('company', out['error'].lower())

    # ── 4.5 no tool calls an LLM itself ───────────────────────────────

    def test_26_no_tool_calls_an_llm(self):
        """The interpreting is the agent's job.

        Reading the session's coworker is NOT an LLM call — it is how
        `gdpr_law_interpret` finds the current company — so the word
        'coworker' is legitimate. What must not appear is an LLM invocation.
        """
        for name in ('gdpr_law_search', 'gdpr_law_get', 'gdpr_law_interpret'):
            code = self._tool(name).code or ''
            for forbidden in ('run(', 'provider', 'chat(',
                              '_okf_summarize_with_coworker',
                              '.generate(', 'completion('):
                self.assertNotIn(
                    forbidden, code,
                    '%s must not call an LLM (found %r)' % (name, forbidden))

    # ── 4.6 an empty corpus is an error message, not an exception ─────

    def test_27_tools_report_an_empty_corpus(self):
        """Every tool must degrade to a message, not raise."""
        empty = lambda self, domain, limit=None: 0  # noqa: E731
        with patch.object(type(self.Article), 'search_count', empty):
            for name, kwargs in (
                ('gdpr_law_search', {'query': 'x'}),
                ('gdpr_law_get', {'article_no': 6}),
                ('gdpr_law_interpret', {'article_no': 6}),
            ):
                out = self._call(name, kwargs)
                self.assertIn('error', out, '%s did not report the empty '
                              'corpus' % name)
                self.assertIn('empty', out['error'].lower())
                self.assertFalse(out.get('retryable', True))

    def test_28_tool_code_does_not_catch_bare_exception_names(self):
        """The sandbox's `__builtins__` is a restricted dict with no
        exception classes, so a bare `except Exception` raises NameError the
        moment the clause is evaluated. The tools must reach the classes
        through `builtins` (aliased at the top of the code).
        """
        import re
        for name in ('gdpr_law_search', 'gdpr_law_get', 'gdpr_law_interpret'):
            code = self._tool(name).code or ''
            aliased = set(re.findall(r'^(\w+)\s*=\s*_b\.\w+', code,
                                     re.MULTILINE))
            for match in re.finditer(r'except\s+([^:\n]+):', code):
                clause = re.sub(r'\s+as\s+\w+$', '',
                                match.group(1).strip()).strip()
                parts = ([part.strip()
                          for part in clause.strip('()').split(',')]
                         if clause.startswith('(') else [clause])
                for part in parts:
                    self.assertTrue(
                        part.startswith('_b.') or part in aliased,
                        '%s: except clause references %r, which is not bound '
                        'in the tool namespace' % (name, part))


@tagged('-at_install', 'post_install')
class TestGdprLawCapability(common.TransactionCase):
    """The agent: skill, tools, and the attachment to the general assistant."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Agent = cls.env.ref(AGENT_XMLID)
        cls.Article = cls.env['gdpr.law.article']

    def _tool(self, name):
        return self.env['ai.tool'].search([('name', '=', name)], limit=1)

    # ── 4.7 the skill ─────────────────────────────────────────────────

    def test_29_skill_exists_and_is_attached(self):
        skill = self.env.ref('gdpr_law_ai.skill_gdpr_reading')
        self.assertTrue(skill.active)
        self.assertTrue(skill.recipe_text)
        self.assertIn(skill, self.Agent.skill_ids)

    def test_30_skill_carries_the_trigger_words(self):
        skill = self.env.ref('gdpr_law_ai.skill_gdpr_reading')
        keywords = (skill.trigger_keywords or '').lower()
        for word in ('gdpr', 'dataskydd', 'artikel', 'rättslig grund',
                     'personuppgift'):
            self.assertIn(word, keywords)

    def test_31_skill_states_the_no_legal_advice_boundary(self):
        """Assert the substance, not one exact phrasing."""
        recipe = self.env.ref('gdpr_law_ai.skill_gdpr_reading').recipe_text
        self.assertIn('cannot determine compliance', recipe)
        self.assertIn('qualified', recipe)
        self.assertIn('legal determination', recipe)

    # ── 4.3-4.5 the tools are attached ────────────────────────────────

    def test_32_tools_exist_and_are_attached(self):
        for name in ('gdpr_law_search', 'gdpr_law_get', 'gdpr_law_interpret'):
            tool = self._tool(name)
            self.assertTrue(tool, 'tool %s missing' % name)
            self.assertEqual(tool.risk_level, 'read_only')
            self.assertIn(tool, self.Agent.tool_ids)

    def test_33_agent_exists_and_is_active(self):
        self.assertTrue(self.Agent.active)
        self.assertEqual(self.Agent.status, 'active')
        self.assertTrue(self.Agent.ai_role)

    # ── 4.8 the attachment is additive and survives an upgrade ────────

    def test_34_agent_attached_to_general_assistant(self):
        coworker = self.env.ref(COWORKER_XMLID)
        link = self.env['ai.coworker.agent'].search([
            ('coworker_id', '=', coworker.id),
            ('agent_id', '=', self.Agent.id),
        ])
        self.assertEqual(len(link), 1, 'GDPR agent must be attached once')
        self.assertEqual(link.role, 'member')

    def test_35_pre_existing_agents_survive(self):
        """The attachment is additive: the assistant's agents remain."""
        coworker = self.env.ref(COWORKER_XMLID)
        attached = coworker.agent_ids.mapped('agent_id')
        for xmlid in ('ai_agent_core.agent_default_core',
                      'ai_agent_core.agent_odoo_business'):
            agent = self.env.ref(xmlid, raise_if_not_found=False)
            if agent:
                self.assertIn(agent, attached,
                              '%s must survive the GDPR attachment' % xmlid)

    def test_36_ensure_attachment_is_idempotent(self):
        """It runs on every upgrade, so repeated runs must add nothing."""
        coworker = self.env.ref(COWORKER_XMLID)
        before = self.env['ai.coworker.agent'].search_count([
            ('coworker_id', '=', coworker.id),
            ('agent_id', '=', self.Agent.id),
        ])
        self.Article._ensure_agent_attachment()
        after = self.env['ai.coworker.agent'].search_count([
            ('coworker_id', '=', coworker.id),
            ('agent_id', '=', self.Agent.id),
        ])
        self.assertEqual(before, after)
        self.assertEqual(after, 1)

    def test_37_ensure_attachment_tolerates_missing_coworker(self):
        """A raising `ref()` would abort the install."""
        orig_ref = self.env.ref

        def fake_ref(xmlid, raise_if_not_found=True):
            if xmlid == COWORKER_XMLID:
                return self.env['ai.coworker']
            return orig_ref(xmlid, raise_if_not_found=raise_if_not_found)

        self.env.__class__.ref = staticmethod(fake_ref)
        try:
            self.Article._ensure_agent_attachment()  # must not raise
        finally:
            self.env.__class__.ref = staticmethod(orig_ref)

    def test_38_attach_function_is_outside_noupdate(self):
        """The regression guard: the <function> must run on upgrade.

        A `<function>` inside `noupdate="1"` runs on install only. Parse the
        data file and walk the function's parent chain — if any ancestor
        carries `noupdate="1"`, the attachment would not survive an upgrade.
        """
        path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            'data', 'gdpr_law_agent.xml')
        root = ET.parse(path).getroot()

        parents = {child: parent for parent in root.iter()
                   for child in parent}
        functions = [el for el in root.iter()
                     if el.tag == 'function'
                     and el.get('name') == '_ensure_agent_attachment']
        self.assertEqual(
            len(functions), 1,
            'expected exactly one _ensure_agent_attachment <function>')

        node = functions[0]
        while node in parents:
            node = parents[node]
            self.assertNotEqual(
                node.get('noupdate'), '1',
                'the <function> sits inside a noupdate block — it would run '
                'on install only and not survive an upgrade')
