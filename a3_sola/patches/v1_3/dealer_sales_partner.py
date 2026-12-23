# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A dealer's Sales Partner carries his login, his Supplier and his company (api/dealers)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS


def execute():
	create_custom_fields({"Sales Partner": PLATFORM_CUSTOM_FIELDS["Sales Partner"]}, ignore_validate=True)
	for field in PLATFORM_CUSTOM_FIELDS["Sales Partner"]:
		frappe.db.set_value("Custom Field", f"Sales Partner-{field['fieldname']}", "module", "Platform", update_modified=False)
	frappe.clear_cache(doctype="Sales Partner")
