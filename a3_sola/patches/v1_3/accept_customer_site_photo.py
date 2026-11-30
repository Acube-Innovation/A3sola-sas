# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Accepting the customer (ACPT) also lists the pre-installation site photo: a row for it on the
running projects' registers."""

import frappe

CODE = "ACPT"
PAPER = "Pre-installation site photo"


def execute():
	for name in frappe.get_all("Installation Stage Log", filters={"parenttype": "Solar Installation",
			"stage_code": CODE, "status": ["!=", "Skipped"]}, pluck="parent", distinct=True):
		inst = frappe.get_doc("Solar Installation", name)
		if any(d.stage_code == CODE and d.document_name == PAPER for d in inst.documents):
			continue
		inst.append("documents", {"stage_code": CODE, "document_name": PAPER, "document_kind": "Expected",
			"is_mandatory": 1})
		inst.flags.ignore_validate_update_after_submit = True
		inst.flags.ignore_mandatory = True
		inst.save(ignore_permissions=True)
