# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Sales Order to Solar Installation.

Phase 2 is a module in this same app, not a separate app, so this is a direct call - there
is no stub, no feature-flag indirection and no cross-app import pattern. Phase 1's logging
stub has been replaced by `create_solar_installation` below.

`build_handoff_payload` remains the single contract describing what Operations needs from
CRM. Phase 3 reads the created installation, not this payload.
"""

import frappe
from frappe.utils import flt

from a3_sola.api.settings import get_value
from a3_sola.solar_crm.doctype.solar_package.solar_package import (
	default_inverter,
	default_module,
)


def build_handoff_payload(sales_order):
	"""Everything Phase 2 needs to open a Solar Installation from a Sales Order."""
	so = frappe.get_doc("Sales Order", sales_order) if isinstance(sales_order, str) else sales_order
	quotation = None
	for item in so.items:
		if item.prevdoc_docname:
			quotation = item.prevdoc_docname
			break
	if not quotation:
		return None

	q = frappe.get_doc("Quotation", quotation)
	if not q.get("solar_consumer"):
		return None

	estimate = frappe.get_doc("Solar Design Estimate", q.solar_design_estimate) if q.solar_design_estimate else None
	consumer = frappe.get_doc("Solar Consumer", q.solar_consumer)

	return {
		"sales_order": so.name,
		"quotation": q.name,
		"company": so.company,
		"solar_consumer": consumer.name,
		"customer": so.customer,
		"solar_design_estimate": q.solar_design_estimate,
		"subsidy_eligibility_check": q.get("subsidy_eligibility_check"),
		"solar_proposal": q.get("solar_proposal"),
		"selected_option": q.get("selected_option"),
		"solar_package": q.get("solar_package"),
		"capacity_kw": flt(q.get("capacity_kw")),
		"subsidy_scheme": q.get("subsidy_scheme"),
		"expected_subsidy_amount": flt(q.get("expected_subsidy_to_customer")),
		"gross_contract_value": flt(so.grand_total),
		"net_payable_by_customer": flt(q.get("net_payable_by_customer")),
		"installation_address": consumer.installation_address,
		"discom": consumer.discom,
		"discom_section": consumer.discom_section,
		"consumer_number": consumer.consumer_number,
		"connection_type": consumer.connection_type,
		"net_meter_mode": estimate.net_meter_mode if estimate else None,
		"statutory": {
			"kseb_application_fee": flt(q.get("kseb_application_fee")),
			"kseb_registration_fee": flt(q.get("kseb_registration_fee")),
			"kseb_registration_refundable": flt(q.get("kseb_registration_refundable")),
			"net_meter_charge": flt(q.get("net_meter_charge")),
			"statutory_total": flt(q.get("statutory_total")),
		},
		"finance": {
			"is_financed": bool(q.get("is_financed")),
			"lender": q.get("lender"),
			"lender_branch": q.get("lender_branch"),
			"loan_scheme": q.get("loan_scheme"),
			"jan_samarth_id": q.get("jan_samarth_id"),
			"loan_sanction_no": q.get("loan_sanction_no"),
			"sanctioned_amount": flt(q.get("sanctioned_amount")),
		},
	}


def create_solar_installation(sales_order):
	"""Create the Solar Installation for a confirmed solar Sales Order.

	Strictly idempotent: re-submitting or amending a Sales Order returns the existing
	installation rather than creating a second. Missing Phase 1 links raise a clear error
	naming what is absent, rather than producing a half-populated record that fails three
	stages later.
	"""
	from frappe import _

	from a3_sola.api import installation_lead, stages

	payload = build_handoff_payload(sales_order)
	if not payload:
		return None

	existing = frappe.db.get_value(
		"Solar Installation",
		{"sales_order": payload["sales_order"], "docstatus": ["<", 2]},
		"name",
	)
	if existing:
		return existing

	missing = [
		label
		for label, value in (
			(_("Solar Consumer"), payload["solar_consumer"]),
			(_("Design Estimate"), payload["solar_design_estimate"]),
			(_("Capacity"), payload["capacity_kw"]),
		)
		if not value
	]
	if missing:
		frappe.throw(
			_("Sales Order {0} cannot open an installation: {1} missing on the source quotation.").format(
				payload["sales_order"], ", ".join(missing)
			),
			title=_("Incomplete Handoff"),
		)

	# Every installation is opened from a lead; the handoff reads it back from the records
	# the quotation carries.
	lead = installation_lead.lead_of(
		payload["solar_consumer"], payload["solar_design_estimate"], payload["solar_proposal"]
	)
	if not lead:
		frappe.throw(
			_("Sales Order {0} cannot open an installation: Customer {1} is not linked to a Lead.").format(
				payload["sales_order"], payload["solar_consumer"]
			),
			title=_("Incomplete Handoff"),
		)

	consumer = frappe.get_cached_doc("Solar Consumer", payload["solar_consumer"])
	package = (
		frappe.get_cached_doc("Solar Package", payload["solar_package"])
		if payload["solar_package"]
		else None
	)
	# A package offers several module and inverter options; the job is built with one of each.
	module = default_module(package) if package else None
	inverter = default_inverter(package) if package else None
	template = stages.resolve_template(
		payload["subsidy_scheme"],
		package.system_type if package else None,
		consumer.consumer_category,
		payload["company"],
	)

	installation = frappe.get_doc(
		{
			"doctype": "Solar Installation",
			"company": payload["company"],
			"lead": lead,
			"solar_consumer": payload["solar_consumer"],
			"customer": payload["customer"],
			"sales_order": payload["sales_order"],
			"quotation": payload["quotation"],
			"solar_design_estimate": payload["solar_design_estimate"],
			"subsidy_eligibility_check": payload["subsidy_eligibility_check"],
			"solar_proposal": payload["solar_proposal"],
			"solar_package": payload["solar_package"],
			"capacity_kw": payload["capacity_kw"],
			"system_type": package.system_type if package else "On-Grid",
			"is_dcr_compliant": package.is_dcr_compliant if package else 0,
			"module_make": module.module_make if module else None,
			"module_wattage": module.module_wattage if module else None,
			"module_count": module.module_count if module else None,
			"inverter_make": inverter.inverter_make if inverter else None,
			"inverter_capacity_kw": inverter.inverter_capacity_kw if inverter else None,
			"installation_address": payload["installation_address"],
			"discom": payload["discom"],
			"discom_section": payload["discom_section"],
			"consumer_number": payload["consumer_number"],
			"connection_type": payload["connection_type"],
			"roof_type": consumer.roof_type,
			"latitude": consumer.latitude,
			"longitude": consumer.longitude,
			"subsidy_scheme": payload["subsidy_scheme"],
			"expected_subsidy_amount": payload["expected_subsidy_amount"],
			"gross_contract_value": payload["gross_contract_value"],
			"net_payable_by_customer": payload["net_payable_by_customer"],
			"net_meter_mode": payload["net_meter_mode"] or "Purchased by Customer",
			"company_funds_subsidy_gap": get_value("company_carries_subsidy_gap") or 0,
			"is_financed": 1 if payload["finance"]["is_financed"] else 0,
			"lender": payload["finance"]["lender"],
			"lender_branch": payload["finance"]["lender_branch"],
			"jan_samarth_id": payload["finance"]["jan_samarth_id"],
			"loan_sanction_no": payload["finance"]["loan_sanction_no"],
			"sanctioned_amount": payload["finance"]["sanctioned_amount"],
			"stage_template": template,
			"order_date": frappe.db.get_value("Sales Order", payload["sales_order"], "transaction_date"),
			"project_manager": frappe.session.user,
		}
	)
	# What the customer's earlier records already know, where the order did not say: the survey
	# the design was made from, the roof as surveyed, the customer's DISCOM ID.
	fill_from_earlier(installation, consumer)
	if installation.is_financed:
		# The loan bank starts as the consumer's own; the quotation's lender, when named, stands.
		for field, value in installation_lead.consumer_bank(installation.solar_consumer, installation.lender).items():
			installation.set(field, installation.get(field) or value)
	installation.flags.ignore_permissions = True
	installation.insert(ignore_permissions=True)
	installation.submit()

	# The installation carries the order (its sales_order); the order, ERPNext's own form,
	# carries nothing back.
	# The order IS the first task. It is complete the moment the job exists.
	from a3_sola.api import tasks

	# The billing plan lives from the order, so the advance milestone is there to trigger
	# the moment the order task completes below. Its failure must never undo a handoff.
	try:
		from a3_sola.api import billing

		billing.ensure_plan_for_installation(installation.name, replay=False)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"a3_sola: billing plan at handoff for {installation.name}")
	tasks.link_document(
		installation.name, "ORD", "Sales Order", payload["sales_order"], status="Completed",
		actual_date=installation.order_date, reference=payload["sales_order"],
	)
	from a3_sola.api import kyc

	kyc.register_for_installation(installation.name)
	return installation.name


def fill_from_earlier(installation, consumer):
	"""Blank fields of a project taken from the customer's earlier records: its site survey (the
	design's, else the customer's latest), the roof (the customer's, else the survey's, else the
	design's) and the DISCOM ID. A value the project already has stays."""
	design = frappe.db.get_value("Solar Design Estimate", installation.solar_design_estimate,
		["site_survey", "roof_type"], as_dict=True) if installation.get("solar_design_estimate") else None
	survey = (design and design.site_survey) or consumer.get("site_survey")
	if survey and not frappe.db.exists("Site Survey", survey):
		survey = None
	values = {
		"site_survey": survey,
		"roof_type": consumer.get("roof_type") or (survey and frappe.db.get_value("Site Survey", survey, "roof_type"))
			or (design and design.roof_type),
		"discom_id": consumer.get("discom_id"),
	}
	for field, value in values.items():
		if value and not installation.get(field):
			installation.set(field, value)
