# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The company always supplies the solar meter, so its mode is no longer asked: the Company's
default comes off (Form 2 prints Yes, api/form2_print)."""

import frappe


def execute():
	name = frappe.db.get_value("Custom Field", {"dt": "Company", "fieldname": "default_solar_meter_mode"})
	if name:
		frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
		frappe.clear_cache(doctype="Company")
