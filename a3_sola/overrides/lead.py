# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Lead: the outreach funnel, moved out of the client's spreadsheet."""

import frappe
from frappe import _

from a3_sola.api import outreach


def validate(doc, method=None):
	outreach.apply_outreach_state(doc)
	check_district_in_state(doc)
	pull_consumer_number(doc)
	dealer_from_owner(doc)


def on_update(doc, method=None):
	sync_customer_name(doc)
	sync_project_loan(doc)


def sync_project_loan(doc):
	"""Loan Required answered again after the project was made: the running project takes it, and
	its tasks follow (SolarInstallation.reapply_task_rules), the Bank Activity coming or going."""
	if doc.get("loan_required") not in ("Yes", "No") or not doc.has_value_changed("loan_required"):
		return
	financed = 1 if doc.loan_required == "Yes" else 0
	for name in frappe.get_all("Solar Installation", filters={"lead": doc.name, "is_financed": 1 - financed,
			"docstatus": ["<", 2], "status": ["not in", ("Closed", "Cancelled")]}, pluck="name"):
		project = frappe.get_doc("Solar Installation", name)
		project.is_financed = financed
		project.flags.ignore_validate_update_after_submit = True
		project.flags.ignore_permissions = True
		project.save()


def sync_customer_name(doc):
	"""A lead renamed once it has its customer renames the customer too; the customer's save
	carries the name on to the ERPNext Customer and its open records (SolarConsumer.sync_name).
	Run after the lead is written, so the customer's own sync back to the lead finds it the same."""
	consumer = doc.get("solar_consumer")
	name = (doc.lead_name or "").strip()
	if not consumer or not name or not doc.has_value_changed("lead_name"):
		return
	if not frappe.db.exists("Solar Consumer", consumer) or frappe.db.get_value("Solar Consumer", consumer, "consumer_name") == name:
		return
	customer = frappe.get_doc("Solar Consumer", consumer)
	customer.consumer_name = name
	customer.flags.ignore_permissions = True
	customer.flags.ignore_mandatory = True
	customer.save()


def dealer_from_owner(doc):
	"""A dealer chosen as the lead's owner is its dealer too: the Dealer field is what lets a
	dealer see a lead (api/partner_scope), so an owner who could not see his own lead would
	make no sense. Staff set it; a dealer cannot hand his lead to another dealer this way."""
	from a3_sola.api.partner_scope import is_partner, partner_kind

	owner = doc.get("lead_owner")
	if not owner or not doc.meta.get_field("a3s_dealer") or is_partner():
		return
	# A dealer login - holding the dealer role and nothing of staff's. Not a role check alone:
	# Administrator holds every role, the dealer's among them.
	if doc.get("a3s_dealer") != owner and partner_kind(owner) == "dealer":
		doc.a3s_dealer = owner


def check_district_in_state(doc):
	"""A district has to belong to the state chosen beside it.

	The form only offers the right districts, but a form is not the only way in - an
	import or an API call can set both fields freely - so the pairing is checked here,
	where every write passes.
	"""
	if not doc.meta.get_field("district") or not doc.get("district"):
		return
	state = frappe.db.get_value("Indian District", doc.district, "state")
	if not doc.get("state"):
		# Nothing to disagree with: take the district's own state.
		doc.state = state
		return
	if state and state != doc.state:
		frappe.throw(
			_("{0} is in {1}, not {2}.").format(doc.district, state, doc.state),
			title=_("District does not match the state"),
		)


def pull_consumer_number(doc):
	"""Copy the consumer number from the lead's own consumer.

	Once a lead has become a consumer, the consumer record holds the number the DISCOM
	issued and the lead should agree with it rather than keep whatever was typed during
	the enquiry. Only from a consumer that points back at this lead: a consumer linked by
	mistake, or one belonging to somebody else, must not write its number onto this lead.

	Runs on every save, so a number corrected on the consumer reaches the lead too.
	"""
	consumer = doc.get("solar_consumer")
	if not consumer or not doc.meta.get_field("consumer_number"):
		return
	row = frappe.db.get_value(
		"Solar Consumer", consumer, ["lead", "consumer_number"], as_dict=True
	)
	if not row or row.lead != doc.name:
		return
	if row.consumer_number and row.consumer_number != doc.get("consumer_number"):
		doc.consumer_number = row.consumer_number


@frappe.whitelist()
def create_solar_consumer(lead, address=None):
	"""Map a Lead's solar fields into a new Solar Consumer and link it back, with the
	installation site and permanent address the desk button asks for."""
	from a3_sola.solar_crm.doctype.solar_consumer.solar_consumer import ADDRESS_PARTS, ADDRESS_PREFIXES

	address = frappe.parse_json(address) or {}
	wanted = {f"{prefix}_{part}" for prefix in ADDRESS_PREFIXES for part in ADDRESS_PARTS} | {"permanent_address_same"}
	doc = frappe.get_doc("Lead", lead)
	doc.check_permission("write")

	if doc.get("solar_consumer"):
		frappe.throw(
			_("Lead {0} is already linked to {1}.").format(
				doc.name, frappe.utils.get_link_to_form("Solar Consumer", doc.solar_consumer)
			)
		)
	if not doc.get("discom"):
		frappe.throw(_("Set the DISCOM on the lead before creating a customer."))

	consumer = frappe.get_doc(
		{
			"doctype": "Solar Consumer",
			"company": doc.company or frappe.defaults.get_user_default("Company"),
			"consumer_name": doc.lead_name,
			"mobile_no": doc.mobile_no or doc.phone,
			"email_id": doc.email_id,
			"consumer_category": doc.get("consumer_category") or "Residential",
			"discom": doc.discom,
			"discom_section": doc.get("discom_section"),
			"consumer_number": doc.get("consumer_number"),
			"connection_type": doc.get("connection_type"),
			"roof_type": doc.get("roof_type"),
			"avg_consumption_units": doc.get("approx_consumption_units"),
			"avg_bill_amount": doc.get("avg_monthly_bill"),
			"approx_capacity_kw": doc.get("approx_capacity_kw"),
			"loan_required": doc.get("loan_required"),
			"billing_frequency": "Bimonthly",
			"lead": doc.name,
			**{k: v for k, v in address.items() if k in wanted and v},
		}
	).insert(ignore_permissions=True)

	doc.db_set("solar_consumer", consumer.name, update_modified=False)
	return consumer.name
