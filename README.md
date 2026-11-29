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
| `gdpr_law_ai` | OKF bridge and law-reading tools for the corpus |
| `gdpr_inventory_templates` | Business-type templates that seed a register |
| `gdpr_ai` | Read-only GDPR review of the AI configuration |
| `gdpr_inventory_templates` | Business-type templates that seed a register — eight verticals, including third-country transfer mechanisms |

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

## Personal data and the OKF index

Personuppgifter indexeras i OKF — medvetet, inte av misstag. Men OKF är byggt
för **kunskap**, och en personuppgift som ligger i indexet måste kunna raderas
ur indexet också, inte bara ur källtabellen.

### `personal_data` — två utfall, inte ett

| `personal_data` | Utgången frist | Källposten raderad |
|---|---|---|
| `false` | arkivera | arkivera (behåll för spårbarhet) |
| `true` | **radera** | **radera** |

Arkivering är rätt för utgången kunskap: posten kan granskas och ångras. En
personuppgift som passerat sin frist får inte "ångras" — att arkivera den
lämnar `summary`, `source_text` och `embedding` kvar, och vektorn kvar i
ivfflat-indexet. Koncept med `personal_data=True` raderas därför, och
raderingen tar vektorn med sig.

Flaggan sätts av **artefakttypens** `okf_contract.personal_data` vid konceptets
skapande. Den sätts inte av den som skapar konceptet — den kan inte veta om
posten bär personuppgifter.

### Två kända gränser

**Kaskadraderingen kräver att källmodellen ärver `ai.okf.mixin`.** `unlink()`-hooken
ligger på mixinen. För `res.partner`, `res.company` och `res.users` kommer
mixinen från **`base_ai`** (`/usr/share/odoo-base/base_ai`) — utan den modulen
bär `res.partner` en artefakttyp men ingen hook, och konceptet överlever
källposten. Installera `base_ai` när personuppgifter ska indexeras.

**`knowledge_graphdb` publicerar inte personuppgifter.** Modulen är under
avveckling (beslut 2026-10-15), men så länge den finns: `exclude_personal_data`
(default `True`) hoppar över modeller vars artefakttyp deklarerar
personuppgifter, och `_may_read()` prövar `ir.rule` för den **anropande**
användaren före publicering. Grafen ligger utanför Odoo och har inga
åtkomstregler — en personuppgift som publicerats dit kan inte nås av en
radering här.

### `gdpr_ai` — granskning, inte omkonfigurering

Val av LLM och AI-medarbetare **är** en behandling. `gdpr_ai` läser
`ai.provider`, `ai.model`, `ai.coworker` och `ai.agent` och producerar en
granskningsrapport. Den skriver ingenting till dem — en modul som tyst
omkonfigurerade AI-stacken för att klara sin egen granskning vore värre än
ingen modul.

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

## What `gdpr_inventory_templates` does

A fresh installation of `gdpr_inventory` has zero inventories, zero categories
and zero data types — the first meeting with the module is a blank form. It is
also a form most people fill in the same way, badly: the purpose is vague, the
retention period is a guess, and the row that would have mattered is missing.

`law_packages` (in odoo-management-system) answers a neighbouring question —
*which laws apply to a restaurant?* It does not answer *which processing
activities does a restaurant perform, and why may it?* Only the second question
produces an Article 30 register. This module is the second question.

### Delivered verticals

IT operations · consulting · restaurant · construction · workshop (consumer
vehicle repair) · accounting · insurance broker / investment advice · law firm.

Rows carry purpose, legal basis with the canonical article reference, the
Swedish qualifier where SFS 2018:218 restricts the ground, the bearing statute,
categories of data subjects and personal data, recipient categories, retention
period, restriction method, and the third-country transfer mechanism.

### The transfer question

Every row can state which Chapter V mechanism makes its transfer lawful —
adequacy, SCC, BCR, derogation, or none — whether a transfer impact assessment
is required, and which supplementary measures make it acceptable.

Two regimes get explicit treatment rather than a hopeful note:

- **United States** — the Data Privacy Framework is an adequacy decision,
  valid but under appeal (T-553/23 dismissed, C-703/25 P pending). It covers
  only certified organisations: an uncertified recipient has no adequacy at
  all, and needs SCC plus a TIA.
- **China** — no adequacy. One of the three PIPL mechanisms is required, and
  splitting transfers to stay below a threshold is expressly prohibited.

For a law firm the question is not a compliance chore but a professional duty:
rule 2.1–2.4 of the Bar Association's rules and 5:6 of the Code of Judicial
Procedure make the lawyer personally responsible for secrecy, so the
client-matter row states `transfer_tool = none` with a reason instead of an SCC
row with a hopeful note. The IT row carries the actual exposure.

Templates carry the *question* and the structure of the answer, never a list of
named suppliers — a hard-coded supplier list is wrong within a year.

### What it refuses

- A template applied without the officer confirming that purposes and retention
  periods were reviewed.
- A row whose article reference disagrees with its legal basis.
- A retention period of zero on an active row.
- A transfer mechanism with no third country named (Art. 30.1(e)).
- A required TIA with no supplementary measures named.

Created inventories start as `draft` and record which template and template row
produced them. Nothing is activated automatically.

### Verifying the citations

```bash
python3 gdpr_inventory_templates/scripts/verify_template_laws.py [--online]
```

Classifies every citation as `OK`, `MYNDIGHET` (AFS/LIVSFS/BFS/…), `ICKE-SFS`
(DPF decision, SCC, PIPL, CAC rules, professional conduct rules) or `FEL`. Only
`FEL` fails the run. `--online` additionally probes data.riksdagen.se — note
that `dok_id` is **not** zero-padded (`sfs-2006-804`), and that designations are
confused easily (the Working Hours Act is 1982:673; 1982:80 is the Employment
Protection Act).
