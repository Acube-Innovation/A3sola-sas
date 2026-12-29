"""Prime's terms state the structure cost as included, without the 1 m height condition."""

import re

import frappe

OLD = r"Solar panel structure cost included only for 1 Mtr height[^<]*"


def execute():
	name = frappe.db.get_value("Company", "PRIME ENTERPRISES", "default_selling_terms")
	terms = name and frappe.db.get_value("Terms and Conditions", name, "terms")
	if terms:
		frappe.db.set_value("Terms and Conditions", name, "terms",
			re.sub(OLD, "Normal Solar panel structure cost included.", terms))
