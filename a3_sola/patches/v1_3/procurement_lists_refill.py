# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Open procurement tasks with an empty material list get it from the package's tab (Structure
for SPROC, Materials for PROC) - the task fills it when saved (api/structure_bom.task_lines)."""

import frappe


def execute():
	for name in frappe.get_all("Installation Task", filters={"task_code": ["in", ["SPROC", "PROC"]],
			"status": ["not in", ["Completed", "Skipped"]]}, pluck="name"):
		doc = frappe.get_doc("Installation Task", name)
		if doc.get("structure_materials" if doc.task_code == "SPROC" else "materials"):
			continue
		doc.save(ignore_permissions=True)
