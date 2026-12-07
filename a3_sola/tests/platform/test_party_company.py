# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A tenant never reads another company's customers, contacts, addresses or users.

ERPNext shares those across companies; with one company per tenant that let a brand-new
customer list the host's clients. These prove the stamp and the strict filter hold, as the
tenant's own admin sees it.
"""

import frappe

from a3_sola.api import party_company, permissions
from a3_sola.tests.platform.test_provisioning_isolation import IsolationTestCase


def _leaf(doctype):
	return frappe.get_all(doctype, filters={"is_group": 0}, pluck="name", limit=1)[0]


class TestPartyCompany(IsolationTestCase):
	def _customer(self, name, company=None):
		doc = frappe.get_doc({
			"doctype": "Customer", "customer_name": name, "customer_type": "Individual",
			"customer_group": _leaf("Customer Group"), "territory": _leaf("Territory"),
			"company": company,
		})
		doc.insert(ignore_permissions=True)
		return doc

	def test_the_filter_is_strict_for_parties(self):
		_job, tenant = self.provision()
		condition = permissions.build_query_conditions(tenant.admin_user, "Customer")
		self.assertIn(frappe.db.escape(tenant.company), condition)
		self.assertNotIn("is null", condition)

	def test_a_tenant_admin_sees_none_of_another_companys_customers(self):
		_job, tenant = self.provision()
		other = self._customer(f"Host client {frappe.generate_hash(length=6)}",
		                       company=self.other_company())
		unstamped = self._customer(f"Old client {frappe.generate_hash(length=6)}")
		frappe.db.set_value("Customer", unstamped.name, "company", None)
		try:
			frappe.set_user(tenant.admin_user)
			visible = frappe.get_list("Customer", pluck="name", limit_page_length=0)
			self.assertNotIn(other.name, visible)
			self.assertNotIn(unstamped.name, visible)
			self.assertFalse(frappe.has_permission("Customer", "read", other.name))
			users = frappe.get_list("User", fields=["name", "a3_sola_tenant"], limit_page_length=0)
			self.assertFalse([u for u in users if u.name != tenant.admin_user and u.a3_sola_tenant != tenant.name])
		finally:
			frappe.set_user("Administrator")

	def test_a_new_contact_takes_the_company_of_what_it_is_attached_to(self):
		_job, tenant = self.provision()
		customer = self._customer(f"Tenant client {frappe.generate_hash(length=6)}", company=tenant.company)
		contact = frappe.get_doc({
			"doctype": "Contact", "first_name": "Linked",
			"links": [{"link_doctype": "Customer", "link_name": customer.name}],
		}).insert(ignore_permissions=True)
		self.assertEqual(contact.company, tenant.company)

	def test_backfill_stamps_what_is_missing(self):
		customer = self._customer(f"Legacy {frappe.generate_hash(length=6)}")
		frappe.db.set_value("Customer", customer.name, "company", None)
		party_company.backfill()
		self.assertTrue(frappe.db.get_value("Customer", customer.name, "company"))

	def other_company(self):
		from a3_sola.setup.install import default_company

		return default_company()
