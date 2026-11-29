# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# Article 28: the processor register.
#
# gdpr_inventory can say "we are a processor in this processing" without being
# able to say for whom, as a sub-processor to whom, or under what agreement.
# Of the fourteen requirements in Article 28.3, one was covered.
#
# SPLIT OF RESPONSIBILITY:
#   agreement_legal  owns the CONTRACT — parties, dates, renewal, signature
#   gdpr.processor   owns the RELATION — who processes for whom, for which
#                    activities, under which of the 28.3 terms
#
# Reimplementing the agreement's lifecycle here would create two registers that
# drift apart. So `agreement` is NOT a dependency: the link is a soft lookup,
# and a GDPR customer without the agreement module can still use this register.
#
# THE CHECKLIST READS THE LAW: the eight obligations of Article 28.3(a)-(h)
# point into the stored corpus, so the text always reads as the regulation
# reads today. A hard-coded selection of eight strings would be a copy that
# drifts at the next amendment.

{
    "name": "GDPR Processor Register",
    "version": "18.0.1.0.0",
    "summary": "Processors and sub-processors with the Article 28.3 terms",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_processor",
    "license": "AGPL-3",
    "description": """
GDPR Processor Register
=======================

Article 28 requires a written contract with every processor, and Article 28.3
lists what that contract must contain. This module is the register of those
relationships.

WHAT IT RECORDS
- the counterparty, and whether they are a processor or a sub-processor
- for a sub-processor: to which processor (Art. 28.2 and 28.4)
- which processing activities the engagement covers
- the authorisation: general or specific, and when it was given
- the eight obligations of Article 28.3(a)-(h), each with a status, the clause
  that carries it, and a note

THE CHECKLIST READS THE LAW
The obligation text is not stored in this module: each row points at the
corresponding point in the stored regulation corpus. It always reads as
Article 28.3 reads today.

"Not applicable" requires a written reason. Every obligation applies unless the
processing makes it impossible, and that needs saying.

THE AGREEMENT IS SOMEWHERE ELSE
The agreement's lifecycle — renewal, notice, termination, signature — is owned
by the agreement module. This register names the counterparty and the terms; it
does not duplicate the contract. When that module is installed, the agreement
status is read from it; when it is not, the register still works.

ARTICLE 30.2
A separate report lists only the processing activities where we act as
processor, in the Article 30.2 column order. It is a different register from the
controller's Article 30.1 report — different columns, different population.
""",
    "depends": [
        "mail",
        "gdpr_inventory",
        "gdpr_law",
    ],
    "data": [
        "security/gdpr_processor_security.xml",
        "security/ir.model.access.csv",
        "views/gdpr_processor_views.xml",
        "report/gdpr_ropa_processor_report.xml",
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}
