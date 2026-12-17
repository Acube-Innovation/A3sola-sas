# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Accept Customer (ACPT) is on every subsidised job, loan or not: the templates say so, and a
running subsidised job that skipped it for having no loan has it back, Pending."""

import frappe

CODE = "ACPT"


def execute():
	frappe.db.set_value("Installation Stage Template Detail", {"stage_code": CODE}, "applicability", "Subsidised Only",
		update_modified=False)
	for row in frappe.get_all("Installation Stage Log", filters={"parenttype": "Solar Installation", "stage_code": CODE,
			"status": "Skipped", "skip_reason": "Self-funded sale"}, fields=["name", "parent"]):
		if frappe.db.get_value("Solar Installation", row.parent, "subsidy_scheme"):
			frappe.db.set_value("Installation Stage Log", row.name, {"status": "Pending", "skip_reason": None},
				update_modified=False)
