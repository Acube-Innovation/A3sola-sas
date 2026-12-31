"""Data for Completion Report: several inverters print as "1KW x 3Nos", not their total."""

import frappe

OLD = '("%gKW" | format(cd.inverter_capacity_kw or 0))'


def execute():
	for name, body in frappe.get_all("Solar Document Template", filters={"template_code": "COMPLETION-REPORT-DATA"},
			fields=["name", "body_template"], as_list=True):
		if OLD in (body or ""):
			frappe.db.set_value("Solar Document Template", name, "body_template",
				body.replace(OLD, "cd.inverter_rating"), update_modified=False)
