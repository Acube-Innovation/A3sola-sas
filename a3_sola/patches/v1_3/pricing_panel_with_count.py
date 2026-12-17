# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A Pricing Option names its panel by specification and count now ("... (5)"): rename the
rows saved by specification alone to the panel row they meant - the default one of that
specification, else its first."""

import frappe

from a3_sola.solar_crm.doctype.solar_package.solar_package import _name, options, panel_name


def execute():
	for name in frappe.get_all("Solar Package", pluck="name"):
		doc = frappe.get_doc("Solar Package", name)
		modules = sorted(options(doc, "modules"), key=lambda m: not m.get("is_default"))
		names = {panel_name(m) for m in modules}
		for row in doc.get("pricing_options") or []:
			if not row.panel or _name(row.panel) in names:
				continue
			module = next((m for m in modules if _name(m.module_specification) == _name(row.panel)), None)
			if module:
				frappe.db.set_value(row.doctype, row.name, "panel", panel_name(module), update_modified=False)
