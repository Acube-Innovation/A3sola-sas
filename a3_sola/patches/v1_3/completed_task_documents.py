# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A completed task whose own record still says Pending (completed from its page after its save
had already completed it, or from the board) has its record say Completed (api/tasks.sync_task_documents)."""

import frappe


def execute():
	from a3_sola.api.tasks import sync_task_documents

	for name in frappe.get_all("Solar Installation", filters={"docstatus": 1}, pluck="name"):
		sync_task_documents(frappe.get_doc("Solar Installation", name))
