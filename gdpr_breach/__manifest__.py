# Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl).
# Article 33/34: the breach register.
#
# WHY THIS IS A SEPARATE MODULE AND NOT PART OF gdpr_inventory:
#
# A personal data breach is not an ordinary deviation. Three things separate it
# from everything mgmtsystem.nonconformity can carry:
#
# 1. THE CLOCK. Article 33.1 requires notification within 72 hours of the
#    controller BECOMING AWARE — not of the case being created. That needs an
#    awareness date that can be set after the fact, and it is meaningless for
#    every other deviation type.
#
# 2. THE REGISTER. Article 33.5 requires documentation of ALL breaches,
#    including those that are not notified. That is a different population from
#    the deviation register: an incident with no corrective action still has to
#    be documented, and a deviation with no personal-data dimension must not
#    end up here.
#
# 3. THE NOTIFICATION IS AN OUTBOUND ACT. not_required / reported /
#    reported_late with an acknowledgement, plus informing the data subjects
#    (Art. 34) as a separate act with its own lifecycle (Art. 33.4 allows
#    information in phases).
#
# WHAT THIS MODULE DOES NOT DO: it does not send anything. A notification is
# recorded here, not transmitted. Sending a legal notification is a human act,
# and a system that automates it also automates the decision behind it.

{
    "name": "GDPR Breach Register",
    "version": "18.0.1.0.0",
    "summary": "Personal data breaches with the 72-hour clock (Art. 33/34)",
    "category": "Administration/Legal",
    "author": "Vertel Sverige AB",
    "website": "https://vertel.se/apps/odoo-gdpr/gdpr_breach",
    "license": "AGPL-3",
    "description": """
GDPR Breach Register
====================

Article 33.5 requires a register of every personal data breach — including the
ones that were not notified. This module is that register.

THE CLOCK
`awareness_date` is when the controller became aware, settable after the fact.
`deadline` is 72 hours later (Art. 33.1), stored and indexed so it can be
searched, and recomputed if the awareness date is corrected. `is_overdue` is
computed AND searchable — a clock you cannot filter on is not a clock.

"Not notifiable" is a real answer, not a missing one: Article 33.1 only
requires notification where the breach is likely to result in a risk. The
module requires a written reason for that decision, because an undocumented
decision not to notify is indistinguishable from an oversight.

NOTIFICATIONS
Each outbound act is a record: to the authority (Art. 33), to the data subjects
(Art. 34), or a supplement (Art. 33.4). A boolean cannot carry "notified
1 March, supplemented 5 March, 412 data subjects informed 6 March".

Whether a notification was late is decided by the clock, not by the user: the
register must show what happened, not what should have happened.

OPTIONAL DEVIATION LINK
`nonconformity_id` is declared only when mgmtsystem.nonconformity is
installed. A breach IS a deviation, but the deviation model requires a partner
(a breach has none) and refuses to close before every action is finished (a
reported breach cannot wait for the root cause analysis).

NOT SENT, RECORDED
The module documents that the authority was informed. It does not inform them.
""",
    "depends": [
        "mail",
        "gdpr_inventory",
    ],
    "data": [
        "security/gdpr_breach_security.xml",
        "security/ir.model.access.csv",
        "data/gdpr_breach_sequence.xml",
        "data/gdpr_breach_cron.xml",
        "views/gdpr_breach_views.xml",
        "report/gdpr_breach_report.xml",
    ],
    "application": True,
    "installable": True,
    "auto_install": False,
}
