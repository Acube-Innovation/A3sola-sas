# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The vendor feasibility report names the scheme's portal right: "PM Surya Ghar Portal ID", not
"PM Surya Shakti". Only that label changes - in every company's template and any edited copy."""

import frappe

OLD, NEW = "PM Surya Shakti Portal ID", "PM Surya Ghar Portal ID"


def execute():
	for table, field in (("Solar Document Template", "body_template"), ("Edited Document", "html")):
		frappe.db.sql(f"update `tab{table}` set `{field}` = replace(`{field}`, %s, %s) where `{field}` like %s",
			(OLD, NEW, f"%{OLD}%"))
