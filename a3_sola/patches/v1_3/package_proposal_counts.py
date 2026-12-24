# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Give every package an Earthing, Lightning Protection and Solar Energy Meter row, with the
counts the proposal has always printed, so each package can change its Nos."""

import frappe

from a3_sola.solar_crm.doctype.solar_package.solar_package import PROPOSAL_COUNTS


def execute():
	for name in frappe.get_all("Solar Package", pluck="name"):
		have = set(frappe.get_all("Solar Package System Item", filters={"parent": name}, pluck="system_type"))
		idx = len(have)
		for system_type, qty in PROPOSAL_COUNTS.items():
			if system_type in have:
				continue
			idx += 1
			frappe.get_doc({"doctype": "Solar Package System Item", "parent": name, "parenttype": "Solar Package",
				"parentfield": "system_items", "idx": idx, "system_type": system_type, "qty": qty, "is_default": 1}).db_insert()
