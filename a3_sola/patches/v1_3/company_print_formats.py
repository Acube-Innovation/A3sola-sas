"""Company > Print Formats: the print each document type uses for a company (api/print_formats).

The home company gets today's formats as its defaults, so it prints as before and the table
shows what it prints in. Every other company keeps the app's formats until it lists its own."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields import CUSTOM_FIELDS

FIELDS = ("a3s_print_formats_sb", "a3s_print_formats")
DEFAULTS = (("Solar Proposal", "Solar Proposal Document"), ("Quotation", "Solar Quotation"))


def execute():
	frappe.reload_doc("solar_crm", "doctype", "company_print_format")
	create_custom_fields({"Company": [f for f in CUSTOM_FIELDS["Company"] if f["fieldname"] in FIELDS]}, update=True)
	frappe.clear_cache(doctype="Company")

	from a3_sola.api.company_defaults import home_company

	company = home_company()
	if not company or not frappe.db.exists("Company", company):
		return
	doc = frappe.get_doc("Company", company)
	listed = {r.document_type for r in doc.get("a3s_print_formats") or []}
	added = False
	for doctype, print_format in DEFAULTS:
		if doctype not in listed and frappe.db.exists("Print Format", print_format):
			doc.append("a3s_print_formats", {"document_type": doctype, "print_format": print_format, "is_default": 1})
			added = True
	if added:
		# The rows only: Company.validate's other checks are not this patch's to answer.
		for row in doc.a3s_print_formats:
			if row.is_new():
				row.db_insert()
