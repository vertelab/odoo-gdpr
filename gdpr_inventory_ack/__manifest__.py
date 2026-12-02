# -*- coding: utf-8 -*-
##############################################################################
#
#    Copyright (C) 2026 Vertel Sverige AB (<https://vertel.se>).
#
#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as
#    published by the Free Software Foundation, either version 3 of the
#    License, or (at your option) any later version.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.
#
#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <http://www.gnu.org/licenses/>.
#
##############################################################################

{
    'name': 'GDPR Inventory: Acknowledgement',
    'version': '1.1',
    # Version ledger: 18.0 = Odoo version. 1 = Major. Non regressionable code.
    # 0 = Minor. 1 = Bug fixes
    'summary': 'The person responsible confirms they know the basis of the processing.',
    'category': 'Administration/Legal',
    'description': '''
GDPR Inventory Acknowledgement
==============================

    A processing activity is an acknowledgeable document. The person responsible
    for it confirms that they know the legal basis it rests on — and the version
    they confirmed is the basis itself.

    WHY the inventory and not the article: a GDPR article is static. There is no
    version to go stale against, and the inventory already points to the article
    through lawsection_id. The meaningful question is not "has Anna read Article
    6.1(f)" but "does Anna know that this processing rests on 6.1(f) and that she
    is responsible for it". That is a property of the inventory.

    The version marker is the legal basis reference together with the purpose
    limitation:

        6.1(f) | Löneadministration

    Those are the two fields that actually constitute the basis. Change either
    and the basis has changed, so the acknowledgement should go stale. Not
    write_date — that would go stale on any edit at all, the same trap
    agreement.revision sets.

    Features:

        - gdpr.inventory implements document.acknowledgement.source
        - Acknowledgement block on the inventory form
        - Coverage: who is missing, who is stale, who is current
    ''',
    'author': 'Vertel Sverige AB',
    'website': 'https://vertel.se/apps/odoo-gdpr/gdpr_inventory_ack',
    'license': 'AGPL-3',
    'depends': [
        'gdpr_inventory',
        'document_ack',
    ],
    'data': [
        'views/gdpr_inventory_views.xml',
    ],
    'application': False,
    'installable': True,
    'auto_install': False,
}
