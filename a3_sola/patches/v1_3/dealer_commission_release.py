# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The links the commission release needs: the accrual entry on the invoice, the invoice on the
dealer's Purchase Invoice line (api/dealers)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS

ONLY = {"Sales Invoice": ("a3s_commission_je",), "Purchase Invoice Item": ("a3s_commission_si",)}


def execute():
	create_custom_fields({d: [f for f in PLATFORM_CUSTOM_FIELDS[d] if f["fieldname"] in names] for d, names in ONLY.items()},
		ignore_validate=True)
	for d, names in ONLY.items():
		for n in names:
			frappe.db.set_value("Custom Field", f"{d}-{n}", "module", "Platform", update_modified=False)
		frappe.clear_cache(doctype=d)
