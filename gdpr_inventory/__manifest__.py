# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution, third party addon
#    Copyright (C) 2004-2017 Vertel Sverige AB (<http://vertel.se>).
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
    'name': 'GDPR Inventory',
    'version': '18.0.1.5.0',
    'license': 'AGPL-3',
    'category': 'Other',
    'summary': 'Inventory for GDPR',
    'description': """
Basic tool to make your data handling GDPR compliant.

Create inventories of all the private data you handle.

Manage consents of data storage and handling.

Set up rules to govern purpose and life span of inventoried data. Once data is no longer allowed to be stored, it can be automatically overwritten, deleted, hidden or flagged for manual processing.
""",
    'images': ['static/description/event_participant.jpg'],
    'author': 'Vertel Sverige AB',
    'website': 'http://www.vertel.se',
    'depends': [
        'mail', 
        'document_page', 
        'data_recycle',
        'gdpr_law',
    ],
    'data': [
        'security/gdpr_security.xml',
        'security/ir.model.access.csv',
        'views/gdpr_consent_views.xml',
        'views/gdpr_object_views.xml',
        'views/gdpr_inventory_views.xml',
        'views/gdpr_restrict_method_views.xml',
        'views/gdpr_views.xml',
        'views/res_partner_views.xml',
        'data/gdpr_data.xml',
        'data/gdpr_cron.xml',
        'data/gdpr_sequence.xml',
        'report/gdpr_ropa_report.xml',
        'report/gdpr_access_response_views.xml',
        'views/gdpr_menus.xml',
    ],
    'demo': ['data/gdpr_demo.xml'],
    'application': True,
    'installable': True,
}
