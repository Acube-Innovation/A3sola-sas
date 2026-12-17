"""Vendor Feasibility Report, point 11: the OEM's name in plain type, only the colon bold - as
the report's other points. A template is a company's to edit, so only this line is replaced."""

import frappe

OLD = 'OEM Name<strong>: {{ company.registered_vendor_name or "" }}</strong>'
NEW = 'OEM Name<strong>:</strong> {{ company.registered_vendor_name or "" }}'


def execute():
	for name, body in frappe.get_all("Solar Document Template", filters={"template_code": "BANK-VENDOR-FEASIBILITY"},
			fields=["name", "body_template"], as_list=True):
		if OLD in (body or ""):
			frappe.db.set_value("Solar Document Template", name, "body_template", body.replace(OLD, NEW),
				update_modified=False)
