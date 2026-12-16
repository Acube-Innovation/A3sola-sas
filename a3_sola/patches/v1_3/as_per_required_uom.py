"""The UOM "As per Required": a package row whose number of units is not fixed. The proposal
prints "As per Required" in place of its quantity (print_cover.qty_text)."""

import frappe


def execute():
	if not frappe.db.exists("UOM", "As per Required"):
		frappe.get_doc({"doctype": "UOM", "uom_name": "As per Required", "must_be_whole_number": 0}).insert(ignore_permissions=True)
