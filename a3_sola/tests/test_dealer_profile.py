# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A dealer's own profile (api/dealer_portal.save_profile) and the welcome sent on creation."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from a3_sola.api import dealer_portal, dealers, portal_users

EMAIL = "test-profile-dealer@example.com"
NEW_NAME = "Test Profile Traders"


def _address(title):
	return frappe.get_doc({"doctype": "Address", "address_title": title, "address_type": "Office",
		"address_line1": "Someone else's road", "city": "Elsewhere", "country": "India", "phone": "1111111111"}
		).insert(ignore_permissions=True).name


class TestDealerProfile(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.get_doc({"doctype": "User", "email": EMAIL, "first_name": "Profile", "last_name": "Dealer",
			"send_welcome_email": 0, "role_profile_name": "Solar Dealer"}).insert(ignore_permissions=True)
		dealers.save(EMAIL, {}, frappe.db.get_value("Company", {}, "name"))

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def save(self, **data):
		frappe.set_user(EMAIL)
		return dealer_portal.save_profile(json.dumps(data))

	def test_addresses_of_others_with_the_same_title_are_left_alone(self):
		others = [_address("Profile Dealer"), _address(NEW_NAME)]
		self.assertFalse(dealers.details(EMAIL).get("phone"))
		self.save(company_name=NEW_NAME)
		self.assertFalse(dealers.details(EMAIL).get("phone"))
		self.save(phone="9999999999", address_line1="1 Road", city="Kochi")
		self.assertEqual(dealers.details(EMAIL)["address_line1"], "1 Road")
		self.assertEqual([frappe.db.get_value("Address", a, "phone") for a in others], ["1111111111"] * 2)
		self.assertEqual([frappe.db.get_value("Address", a, "address_title") for a in others], ["Profile Dealer", NEW_NAME])

	def test_partial_save_keeps_the_rest(self):
		self.save(company_name=NEW_NAME, pan="ABCDE1234F")
		self.save(phone="8888888888")
		saved = dealers.details(EMAIL)
		self.assertEqual((saved["company_name"], saved["pan"], saved["phone"]), (NEW_NAME, "ABCDE1234F", "8888888888"))

	def test_bad_pan_and_foreign_logo_are_refused(self):
		self.assertRaises(frappe.ValidationError, self.save, pan="x")
		self.assertRaises(frappe.PermissionError, self.save, logo="/files/someone-else.png")

	def test_payment_request_needs_pan_and_bank(self):
		frappe.set_user(EMAIL)
		self.assertRaisesRegex(frappe.ValidationError, "PAN and bank details", dealer_portal.request_payment, "none")
		self.save(pan="ABCDE1234F", account_no="123456", ifsc="SBIN0000001")
		frappe.set_user(EMAIL)
		# past the profile check: now refused only because there is no such invoice
		self.assertRaises(frappe.PermissionError, dealer_portal.request_payment, "none")

	def test_failed_welcome_reports_false_and_leaves_no_retry(self):
		# commit is patched out: the mail queue commits, which would keep the test's records.
		refuse = patch("frappe.email.doctype.email_queue.email_queue.SendMailContext.fetch_smtp_server",
			side_effect=OSError("mailbox refused"))
		account = patch("a3_sola.api.portal_share._outgoing_account",
			return_value=frappe._dict(email_id="from@example.com"))
		with refuse, account, patch.object(frappe.db, "commit"), patch.object(frappe, "are_emails_muted", return_value=False), \
				patch.dict(frappe.flags, {"in_test": False}):
			self.assertFalse(portal_users._email_welcome(EMAIL))
		self.assertFalse(frappe.db.exists("Email Queue Recipient", {"recipient": EMAIL}))
		with patch("a3_sola.api.portal_share._outgoing_account", return_value=None):
			self.assertFalse(portal_users._email_welcome(EMAIL))
