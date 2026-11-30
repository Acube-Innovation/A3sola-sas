# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Running projects take what the customer's earlier records know, where they are blank: the site
survey, the roof and the DISCOM ID (api/handoff.fill_from_earlier, as a new project does)."""

import frappe

FIELDS = ("site_survey", "roof_type", "discom_id")


def execute():
	from a3_sola.api.handoff import fill_from_earlier

	for name in frappe.get_all("Solar Installation", filters={"docstatus": ["<", 2]}, pluck="name"):
		inst = frappe.get_doc("Solar Installation", name)
		if not inst.solar_consumer or not frappe.db.exists("Solar Consumer", inst.solar_consumer):
			continue
		before = {f: inst.get(f) for f in FIELDS}
		fill_from_earlier(inst, frappe.get_doc("Solar Consumer", inst.solar_consumer))
		changed = {f: inst.get(f) for f in FIELDS if inst.get(f) != before[f]}
		if changed:
			frappe.db.set_value("Solar Installation", name, changed, update_modified=False)
