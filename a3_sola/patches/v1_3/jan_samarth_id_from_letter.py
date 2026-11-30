# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A Jan Samarth task whose Digital Approval Letter gives another reference than the one typed on
it takes the letter's - the official one - and the job and its loan applications with it
(api/approval_letter.apply_to_task)."""

import frappe


def execute():
	from a3_sola.api import approval_letter
	from a3_sola.solar_operations.doctype.installation_task.installation_task import approval_letters

	for name in frappe.get_all("Installation Task", filters={"task_code": "DAL", "docstatus": 0}, pluck="name"):
		task = frappe.get_doc("Installation Task", name)
		for f in approval_letters(task):
			found = approval_letter._read_file(f["file_url"])
			if found.get("reference"):
				approval_letter.apply_to_task(task, found)
				break
