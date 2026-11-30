# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# Find the personal data that nobody declared.
#
# gdpr_inventory can say which MODELS process personal data and which FIELDS
# carry it (fields_ids). Neither catches free text: a support ticket, a project
# log or a deviation description is Text/Html, Odoo does not know it holds a
# personal identity number, and the inventory does not see it.
#
# The consequence is concrete: restrict_objects() clears gdpr.object RECORDS,
# so free text in a record that is KEPT is never touched — and an Article 15
# export reads the declared fields and misses it. type_of_personal_data exists
# with the value 'special', but grep for 'type_of_personal_data ==' across
# odoo-gdpr returns nothing: no rule reads it.
#
# WHAT THIS MODULE DOES: recognition patterns as data, a bounded scan that
# reads a SAMPLE of records, and an assessment per field x pattern that a human
# confirms. It marks fields.
#
# WHAT IT DOES NOT DO: it masks, clears or deletes nothing. That is
# gdpr-field-level-restriction. It also does not scan attachments — a PDF needs
# OCR, which is a different capability.

{
    "name": "GDPR Free-Text Classification",
    "version": "18.0.1.0.0",
    "summary": "Find personal data in free-text fields nobody declared",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_freetext",
    "license": "AGPL-3",
    "description": """
GDPR Free-Text Classification
=============================

A support ticket, a project log, a deviation description: Text and Html fields
that hold personal data without anyone having declared it. Odoo cannot see it,
and the inventory does not either — so retention clears the record and leaves
the text, and an Article 15 export misses it.

WHAT IT DOES

- A register of recognition patterns — Swedish personal identity number,
  e-mail, phone, card number, IP — and a custom pattern for your own identifier.
- A scan that reads a BOUNDED SAMPLE of records and records, per field and
  pattern, how many hits it found.
- An assessment per hit that a human confirms or dismisses with a reason.
- A confirmed special-category hit warns when the inventory is classified as
  general. It never changes the classification for you.

THE SAMPLE IS THE HONEST PART

An unbounded search over half a million partners is an incident, not an
analysis. But "no hits" must never be read as "no personal data" — so every
result states how many records were actually read, next to how many exist.

CONFIRMATION IS THE OTHER HONEST PART

A regular expression that produces false positives builds a register out of
noise. A field called `reference` holding sixteen digits is not a card number.
Nothing changes until a person has looked, and dismissing a hit requires a
reason.

WHAT IT DOES NOT DO

It marks fields. It does not mask, clear or delete anything — that is
gdpr-field-level-restriction. It does not scan attachments either: a PDF needs
OCR, which is a different capability.
""",
    "depends": [
        "gdpr_inventory",
    ],
    "data": [
        "security/gdpr_freetext_security.xml",
        "security/ir.model.access.csv",
        "data/gdpr_field_patterns.xml",
        "data/gdpr_freetext_cron.xml",
        "views/gdpr_freetext_views.xml",
    ],
    "application": False,
    "installable": True,
    "auto_install": False,
}
