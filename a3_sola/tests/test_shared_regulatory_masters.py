# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The masters a regulator or the government sets are one record for every company.

A second company's design estimate used to pick up the first company's tariff - looked up
by the shared DISCOM, whichever company's copy was touched last - and was refused as a
cross-company link. With no company on the tariff, the fee schedule, the subsidy scheme and
the grid rules there is nothing for the check to refuse.
"""

import frappe
from frappe.tests.utils import FrappeTestCase

from a3_sola.api.company_defaults import company_default
from a3_sola.api.portal_fields import COMPANY_REFERENCE
from a3_sola.registry import all_permission_doctypes

SHARED = ("Electricity Tariff", "Statutory Fee Schedule", "Subsidy Scheme", "Grid Regulation Rule")


class TestSharedRegulatoryMasters(FrappeTestCase):
	def test_they_carry_no_company(self):
		for doctype in SHARED:
			self.assertFalse(frappe.get_meta(doctype).has_field("company"), doctype)

	def test_they_are_not_held_to_a_company(self):
		permission = set(all_permission_doctypes())
		for doctype in SHARED:
			self.assertNotIn(doctype, permission, doctype)
			self.assertNotIn(doctype, COMPANY_REFERENCE, doctype)

	def test_the_settings_default_is_every_companys(self):
		default = frappe.db.get_single_value("A3 Sola Settings", "default_tariff")
		if not default:
			self.skipTest("no default tariff on this site")
		self.assertEqual(company_default("default_tariff", "Any Other Company"), default)
