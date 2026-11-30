# GDPR Applicability Matrix

Art. 5.2 and 24 require the controller to **demonstrate** compliance. In
practice that is the same artefact as a Statement of Applicability: *which
requirements apply to us, which do not, why, and how is each evidenced?*

This module is that artefact for the GDPR.

## The tri-state, and why it needs two fields

An applicability row has three possible states, not two:

| State | `decided` | `applicable` | Meaning |
|---|---|---|---|
| Undecided | `False` | `False` | Nobody has asked |
| Applies | `True` | `True` | The obligation is ours |
| Does not apply | `True` | `False` | Assessed and excluded — **justification required** |

Odoo has no unset Boolean. A single `applicable` field therefore cannot tell
"we assessed it and it does not apply" from "nobody has looked". Collapsing
them is how an empty matrix comes to look complete — and how a missing
assessment comes to look like a negative one.

The matrix reports `unset_count`, and `action_complete()` refuses while it is
above zero.

## Why not extend `mgmtsystem_soa`

Three measured reasons, not preferences:

1. **`standard` is a hard Selection copied in four modules** —
   `mgmtsystem_clause`, `mgmtsystem_gap`, `mgmtsystem_policy`, `mgmtsystem_soa`.
   Adding GDPR means changing all four at once, or the SoA can select GDPR
   while the gap analysis cannot.
2. **`mgmtsystem_soa` has no menu.** Grep for `menuitem` in its views returns
   zero. The module is installed but unreachable; the pattern has never been
   used in production.
3. **GDPR articles are not ISO clauses** — no `parent_id` hierarchy, no
   `clause_number` ordering. Putting them in `mgmtsystem_clause` would mix
   three concepts in one table, separated by a string.

The **shape** is copied: `applicable` + `justification` + `evidence`, with
`justification` visible only when the article does not apply and `evidence`
only when it is implemented. The **table** is not.

## Applicability vs gap analysis

They answer different questions and both are needed:

| Question | Artefact |
|---|---|
| "Is this requirement ours at all?" | this module (`applicable` + `justification`) |
| "How far have we come with it?" | `mgmtsystem.gap.line` — status conformant / partially / non-conformant |

The gap analysis exists in `odoo-management-system`. **Use it as it is; do not
copy it here.** Building a third model with an almost identical field structure
is the mistake the ISO common-core proposal criticised.

## Seeding

A new matrix seeds one row per article **5–49** from `gdpr.law.article`:

- Chapters I (scope and definitions) and IX–XI (supervisory cooperation, final
  provisions) are not obligations a controller assesses.
- Seeded from the corpus, not a hand-written list. A hand-written list goes
  stale when the corpus is regenerated, and a missing row looks like "not
  applicable" rather than "nobody asked".
- `action_reseed()` adds rows for articles that appear after the matrix was
  created.

## Dependencies

- `gdpr_law` — **hard**. The articles.
- `gdpr_inventory` — **not a dependency**. The matrix is useful without a
  processing register, and a customer who only wants the matrix should not have
  to install one.
- `mgmtsystem_action` — **soft**. `action_ids` is declared in `_auto_init()`
  only when the model exists; the action plan is a bonus.

## Legal mapping

| Article | What it requires | Where it lives |
|---|---|---|
| 5.2 | Demonstrate compliance | this matrix, in full |
| 24 | Controller responsibility | this matrix + `gdpr_inventory` |
| 30 | Record of processing | `gdpr_inventory` |
| 35 | DPIA where processing is high-risk | the matrix says whether art. 35 applies; the DPIA itself is a separate capability |
