"""Company Print Format's Letter Head is `print_letter_head`: Frappe filled a field named
`letter_head` with the site's default letter head on every new row, so a company's format
printed on another company's letterhead. Rows whose letter head was set keep it."""

import frappe
from frappe.model.utils.rename_field import rename_field


def execute():
	frappe.reload_doc("solar_crm", "doctype", "company_print_format")
	if frappe.db.has_column("Company Print Format", "letter_head"):
		rename_field("Company Print Format", "letter_head", "print_letter_head")
