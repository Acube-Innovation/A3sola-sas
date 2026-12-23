# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The dealer commission fields on Sales Order and Sales Invoice (api/dealers)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS

DOCTYPES = ("Sales Order", "Sales Invoice")


def execute():
	create_custom_fields({d: PLATFORM_CUSTOM_FIELDS[d] for d in DOCTYPES}, ignore_validate=True)
	for d in DOCTYPES:
		for field in PLATFORM_CUSTOM_FIELDS[d]:
			frappe.db.set_value("Custom Field", f"{d}-{field['fieldname']}", "module", "Platform", update_modified=False)
		frappe.clear_cache(doctype=d)
