# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Give every lead with a sent proposal its follow-up stage and date. A lead gets them only as
it is saved, and a converted lead without a stage is not on the dashboard."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api.outreach import apply_outreach_state
from a3_sola.patches.v1_3.proposal_sent_stage import NEW_FIELDS
from a3_sola.setup.custom_fields import CUSTOM_FIELDS

FIELDS = ("outreach_stage", "next_followup_date", "followup_status", "a3s_followup_stage")


def execute():
	# after_migrate makes custom fields only after the patches.
	create_custom_fields({dt: [f for f in CUSTOM_FIELDS[dt] if f["fieldname"] in NEW_FIELDS] for dt in ("Company", "Lead")},
		ignore_validate=True)
	leads = frappe.db.sql_list("""select distinct p.lead from `tabSolar Proposal` p
		join `tabSolar Proposal Version` v on v.parent = p.name
		join `tabLead` l on l.name = p.lead
		where p.docstatus < 2 and v.sent_on is not null""")
	for name in leads:
		doc = frappe.get_doc("Lead", name)
		before = {f: doc.get(f) for f in FIELDS}
		apply_outreach_state(doc)
		after = {f: doc.get(f) for f in FIELDS if doc.get(f) != before[f]}
		if after:
			frappe.db.set_value("Lead", name, after, update_modified=False)
