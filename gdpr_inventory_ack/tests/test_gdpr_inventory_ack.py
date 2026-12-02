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

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestGdprInventoryAck(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Ack = cls.env["document.acknowledgement"]
        cls.Inventory = cls.env["gdpr.inventory"]
        cls.employee = cls.env["hr.employee"].create({"name": "Test DPO"})
        cls.category = cls.env["gdpr.category"].create({"name": "HR"})
        cls.lawsection = cls.env["gdpr.lawsection"].create({
            "name": "6.1(f) Berättigat intresse",
            "article_ref": "6.1(f)",
        })
        cls.inventory = cls.Inventory.create({
            "name": "Löneadministration",
            "category": cls.category.id,
            "lawsection_id": cls.lawsection.id,
            "purpose_limitation": "Löneutbetalning och skatteredovisning",
            "user_id": cls.env.user.id,
        })

    def test_inventory_is_a_source(self):
        source = self.env["document.acknowledgement.source"]
        self.assertTrue(source._ack_is_source("gdpr.inventory"))

    def test_version_label_is_basis_and_purpose(self):
        self.assertEqual(
            self.inventory._ack_version_label(),
            "6.1(f) | Löneutbetalning och skatteredovisning",
        )

    def test_acknowledgement_records_the_basis(self):
        ack = self.Ack.create({
            "employee_id": self.employee.id,
            "source": "gdpr.inventory,%s" % self.inventory.id,
            "state": "done",
        })
        self.assertIn("6.1(f)", ack.version)
        self.assertFalse(ack.is_stale)

    def test_changing_the_legal_basis_makes_it_stale(self):
        ack = self.Ack.create({
            "employee_id": self.employee.id,
            "source": "gdpr.inventory,%s" % self.inventory.id,
            "state": "done",
        })
        other = self.env["gdpr.lawsection"].create({
            "name": "6.1(a) Samtycke",
            "article_ref": "6.1(a)",
        })
        self.inventory.lawsection_id = other
        ack.env.invalidate_all()
        self.assertTrue(ack.is_stale)
        self.assertIn("6.1(a)", ack.current_version)

    def test_changing_the_purpose_makes_it_stale(self):
        ack = self.Ack.create({
            "employee_id": self.employee.id,
            "source": "gdpr.inventory,%s" % self.inventory.id,
            "state": "done",
        })
        self.inventory.purpose_limitation = "Något helt annat"
        ack.env.invalidate_all()
        self.assertTrue(ack.is_stale)

    def test_coverage_separates_missing_from_stale(self):
        role = self.env.ref("document_ack.role_all_staff")
        self.inventory.ack_required_role_ids = [(6, 0, role.ids)]
        self.employee.ack_role_ids = [(6, 0, role.ids)]

        coverage = self.inventory._acknowledgement_coverage()
        self.assertIn(self.employee, coverage["missing"])

        self.Ack.create({
            "employee_id": self.employee.id,
            "source": "gdpr.inventory,%s" % self.inventory.id,
            "state": "done",
        })
        coverage = self.inventory._acknowledgement_coverage()
        self.assertIn(self.employee, coverage["ok"])
