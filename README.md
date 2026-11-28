# odoo-gdpr

Privacy program management for the General Data Protection Regulation (GDPR).

## Modules

| Module | Purpose |
|---|---|
| `gdpr_inventory` | Record of processing activities (Art. 30), consent register, retention rules |
| `gdpr_inventory_tier_validation` | Tier validation on the inventory before it can be activated |
| `gdpr_portal` | Portal where data subjects see, download and manage their own data |
| `gdpr_law` | Regulation (EU) 2016/679 as structured, citable data (99 articles, 173 recitals) |
| `gdpr_law_se` | SFS 2018:218 from the Riksdag, with per-provision periods of force |

## What `gdpr_law` does

The regulation as data, so an inventory can cite the provision it relies on
instead of a six-way flag.

- **99 articles, 388 paragraphs, 348 points, 173 recitals** — extracted from the
  authentic EUT publication bundled at
  `gdpr_inventory/docs/CELEX_32016R0679_SV_TXT.pdf` (L 119/1, 4.5.2016,
  Swedish, `author = Publications Office`).
- **Citable down to the point.** `Article.resolve_reference("6.1(f)")` returns
  exactly one sentence. A reference that resolves to nothing raises instead of
  silently returning an empty recordset.
- **Provenance, not trust.** Each source records publisher, EUT reference,
  CELEX and the SHA-256 of the file it came from. `action_verify()` compares
  the checksum and reports a mismatch without ever rewriting the corpus.
- **Static by design.** No cron fetches the regulation. EUR-Lex answers 202
  behind an AWS WAF challenge, and the CELLAR RDF is 62 MB of ontology — the
  bundled PDF is the source of record.
- **Searchable by meaning.** Articles are OKF concepts (`kind = knowledge`,
  `personal_data = false`), and three `ai.tool` records — `gdpr_law_search`,
  `gdpr_law_get`, `gdpr_law_interpret` — let an agent find a provision, read
  it, and apply it to the company. No tool calls an LLM itself, and the skill
  carries the no-legal-advice boundary.

### Extracting the corpus

The data XML is committed. To regenerate it after changing the extractor:

```bash
python3 scripts/extract_gdpr_pdf.py \
    --pdf gdpr_inventory/docs/CELEX_32016R0679_SV_TXT.pdf \
    --out gdpr_law/data
python3 scripts/test_extract.py
```

The extractor is not in the manifest and never runs on install. The tests
assert specific provisions — article 6.1 has six points and not twelve,
article 30.1(d) is categories of recipients, recital 165 is not GDPR article
17 — because a count can be right while the segmentation is wrong.

## What `gdpr_law_se` does

- **SFS 2018:218 as provisions**, fetched from `data.riksdagen.se` by document
  id (free-text search does not find the act).
- **Periods of force per provision.** The act contains `1 kap. 3 §` twice —
  once ceasing and once entering into force on 2027-01-01 — and both are kept,
  so an inventory can be explained with the law in force on its date.
- **A sync that reports before it writes.** Added, changed and removed
  provisions are shown first; the wizard requires an explicit *Apply*. An
  unchanged sync writes no rows.

⚠ **Frozen test copy.** `gdpr_law_se/tests/data/` holds a copy of the act text
so tests never touch the network. When the act is amended, that copy must be
refreshed or the tests assert an old wording.

## What `gdpr_inventory` does

- **Inventory of processing activities** — one record per processing activity,
  with the fields Article 30.1 requires: controller and DPO, purposes,
  categories of data subjects and personal data, recipient categories,
  third-country transfers with safeguards, retention limits, and security
  measures.
- **Consent register** — who consented, when, and when it was withdrawn
  (Art. 7). Withdrawal is recorded as a state change with a chatter message.
- **Retention and automatic restriction** — an inventory declares a domain and
  a restriction method. A daily cron flags matching records and then applies
  the method: erase, hide (archive), pseudonymise, manual, or custom code.
- **Purpose scoping** — every inventory carries a purpose (legal basis), and
  the purpose follows into the object, consent and partner drill-downs so a
  list always says *why* the records are processed.
- **Restriction log** — every restriction writes a `gdpr.log` entry *before*
  the data is changed, so an interrupted run can be inspected.

## What `gdpr_inventory` does not do

- **`encrypt` is not implemented.** The restriction type exists in the
  selection, but selecting it raises a clear error instead of silently doing
  nothing. Encryption of personal data fields is a separate concern.
- **No document storage.** Processing agreements, DPIAs and policies belong in
  the DMS (`dms_gdpr`), not here.
- **No signature.** Signed consents and agreements belong in `sign_gdpr`.
- **No data subject portal.** The portal (`gdpr_portal`) reads the inventory;
  it is not part of this module.
- **No AI assistance.** `gdpr_ai` is parked; see
  `openspec/changes/gdpr-18-repair-and-extend/design.md` (D7).

## Retention safety

Restriction never deletes on the first run:

1. A new inventory defaults to `dry_run = True`. The cron logs what *would* be
   restricted and changes nothing.
2. When dry run is switched off, matching objects are flagged `restricted` and
   a `gdpr.log` entry is written **before** any record is touched.
3. Each object is then restricted inside its own savepoint. A failure on one
   record does not abort the batch; it is logged and the next record runs.
4. Erase and hide are executed through Odoo's `data_recycle` mechanism, not a
   bespoke deletion routine.

**Consent-based processing is only restricted when the consent is withdrawn.**
If the inventory's legal basis is consent, `_get_restrict_objects()` restricts
only objects whose consent state is `withdrawn`. An inventory with a consent
basis and no withdrawn consents therefore restricts nothing — by design.

## Requirements

- Odoo 18.0
- `mail`, `document_page`, `data_recycle`
