# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Total Pipeline kW card leaves out "No Feasibility" leads too; a card whose filters were
changed by hand is left as it is. The card is only seeded when missing (setup/dashboard)."""

import json

import frappe

CARD = "Total Pipeline kW"
OLD = [["solar_lead_status", "not in", ["Closed / Unresponsive", "Not Interested"]]]
NEW = [["solar_lead_status", "not in", ["Closed / Unresponsive", "Not Interested", "No Feasibility"]]]


def execute():
	filters = frappe.db.get_value("Number Card", CARD, "filters_json")
	if filters and json.loads(filters) == OLD:
		frappe.db.set_value("Number Card", CARD, "filters_json", json.dumps(NEW))
