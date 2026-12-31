# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Leads whose proposal was sent on the day it was made sat at "Step 2: 24hr Nudge": the
proposal made that day moved them back from "Completed: Proposal Sent"
(api/outreach.apply_proposal, now fixed). Their outreach fields are worked out again from
their log; nothing else on the lead changes."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields import CUSTOM_FIELDS
from a3_sola.api.outreach import SENT_STEP, apply_outreach_state, compute_followup_status


NEW_FIELDS = ("a3s_followup_days", "a3s_followup_stage")


def execute():
	# The lead's save reads these, and after_migrate makes custom fields only after the patches.
	create_custom_fields({dt: [f for f in CUSTOM_FIELDS[dt] if f["fieldname"] in NEW_FIELDS] for dt in ("Company", "Lead")},
		ignore_validate=True)
	leads = frappe.get_all("Outreach Log", filters={"parenttype": "Lead", "outreach_step": SENT_STEP}, pluck="parent", distinct=True)
	fields = ("outreach_stage", "next_followup_date", "followup_status")
	for name in leads:
		doc = frappe.get_doc("Lead", name)
		before = {f: doc.get(f) for f in fields}
		apply_outreach_state(doc)
		compute_followup_status(doc)
		after = {f: doc.get(f) for f in fields if doc.get(f) != before[f]}
		if after:
			frappe.db.set_value("Lead", name, after, update_modified=False)
