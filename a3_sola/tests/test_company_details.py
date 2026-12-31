"""Administration > Company Details: the Default bank / scanner row is what the company prints."""

import frappe
from frappe.tests.utils import FrappeTestCase

from a3_sola.overrides.company import apply_default_account


def company(*rows):
	doc = frappe.new_doc("Company")
	for row in rows:
		doc.append("a3s_payment_accounts", row)
	return doc


BANK = {"account_name": "A", "bank_name": "B", "account_no": "1", "ifsc": "I"}


class TestCompanyDetails(FrappeTestCase):
	def test_default_row_is_copied(self):
		doc = company(BANK, {**BANK, "account_no": "2", "qr_image": "/files/q.png", "is_default": 1})
		apply_default_account(doc)
		self.assertEqual((doc.payee_bank_account_no, doc.payment_qr_code), ("2", "/files/q.png"))

	def test_qr_alone_clears_the_bank(self):
		doc = company({"account_name": "Scanner", "qr_image": "/files/q.png"})
		doc.payee_bank_account_no = "old"
		apply_default_account(doc)
		self.assertEqual((doc.payee_bank_account_no, doc.payee_legal_name, doc.payment_qr_code), (None, None, "/files/q.png"))

	def test_refused(self):
		for rows in ((BANK, BANK), ({"bank_name": "B"},), ({},)):
			self.assertRaises(frappe.ValidationError, apply_default_account, company(*rows))
