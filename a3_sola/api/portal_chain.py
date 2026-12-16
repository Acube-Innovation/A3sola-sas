# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The next step from one record to the next, along the solar chain.

A lead becomes a consumer; a consumer gets a proposal. The portal shows that as one
button per step on the record's own page, which turns into a card once the step is done.
This module holds the whole declaration - what may be created from what, which fields
carry across, and where the link between the two records lives - so a page renders the
chain without knowing anything about the doctypes in it.

Nothing here writes. `a3_sola.api.portal_crud.create_record` does the write and asks this
module what to carry across; the pages ask it what to show.
"""

import frappe
from frappe import _

from a3_sola.api.settings import get_value
from a3_sola.api import partner_scope

# The chain is linear: Lead > Solar Consumer > Site Survey > Solar Design Estimate >
# Subsidy Eligibility Check > Solar Proposal > Quotation > Sales Order > Project. Each source
# doctype therefore declares exactly one step - the record made next from it - so a page
# offers one thing to do and the sequence cannot be taken out of order.
#
#   slug/doctype   where the step leads
#   link_field     the field ON THE SOURCE that points at the target, when there is one.
#                  Its absence means the link lives on the target instead, and the target
#                  is found by searching for it.
#   child_link     where the target records the source in a child table instead of a
#                  field of its own, as ERPNext's Sales Order Item does for a Quotation.
#   via            a dotted path to an ERPNext mapper. Its presence means the step is a
#                  POST that builds the whole document, not a create form.
#   make           a dotted path to a function that creates the target from the source's
#                  name and returns its name - for a target with more to it than a mapper
#                  (the project, opened by the handoff). Posted, like `via`.
#   prepare        a dotted path to a function run on the source before the create form
#                  opens (the customer, made from the lead so a survey has one). Posted,
#                  like `make`, but it ends on the create form rather than on a record.
#   open           "edit": the record `make` created opens in its edit form, not its page.
#   requires_submitted  the step `requires` names must have produced a submitted record,
#                  not just a record.
#   needs_submit   the source must be submitted before the step is offered.
#   map            target fieldname -> source fieldname, or a tuple of source fieldnames
#                  meaning "the first of these that has a value"
#   defaults       target fieldname -> a literal, used only when the map produced nothing
#   upstream       target fieldname -> "Doctype.field" (or a tuple of them, first set wins),
#                  read from the customer's other records - its lead, customer, survey, design
#                  - when the source itself does not hold it (UPSTREAM). Used only where the map
#                  produced nothing; a Select takes only a value it offers, through `convert`.
#   convert        target fieldname -> {value: target value}, for a Select whose choices are
#                  worded differently on the record it is read from
#   card_*         what the card shows once the step is done
#   needs_setting  an A3 Sola Settings check that must be on for the step to be offered
#   kind_label     what the card calls the target, where the portal's name for it is not
#                  the doctype's (a Solar Installation is a project)
CHAIN = {
	"Lead": [
		{
			"key": "consumer",
			"slug": "consumers",
			"doctype": "Solar Consumer",
			"label": "Create customer",
			"icon": "user",
			"link_field": "solar_consumer",
			# Made at once from the lead and opened to edit: no create form in between.
			"make": "a3_sola.api.portal_chain.make_customer_from_lead",
			"open": "edit",
			"card_title": "consumer_name",
			"card_subtitle": "consumer_number",
			"card_subtitle_label": "Consumer no.",
			"map": {
				"salutation": "salutation",
				"consumer_name": ("lead_name", "company_name"),
				"mobile_no": ("mobile_no", "phone"),
				# The lead's number is kept as it was given, whoever's it is.
				"lead_mobile_no": ("mobile_no", "phone"),
				"email_id": "email_id",
				"gender": "gender",
				"consumer_category": "consumer_category",
				"discom": "discom",
				"discom_section": "discom_section",
				"consumer_number": "consumer_number",
				"connection_type": "connection_type",
				"roof_type": "roof_type",
				"avg_consumption_units": "approx_consumption_units",
				"avg_bill_amount": "avg_monthly_bill",
				# What the customer asked for: the size, and whether they will take a loan.
				"approx_capacity_kw": "approx_capacity_kw",
				"loan_required": "loan_required",
				"company": "company",
				"customer": "customer",
				"lead": "name",
				# The dealer who brought the lead brings the customer.
				"dealer": "a3s_dealer",
				# Where the lead is is where the plant usually goes.
				"site_city": "city",
				"site_district": "district",
				"site_state": "state",
			},
			"defaults": {"consumer_category": "Residential", "billing_frequency": "Bimonthly"},
		},
		# The lead's page offers the three documents that follow as well, so a job that is
		# ready to move does not have to go through the customer's page to do it. Each
		# takes whatever the lead already knows.
		{
			"key": "survey",
			"slug": "site-surveys",
			"doctype": "Site Survey",
			"label": "Create site survey",
			"icon": "pin",
			"link_field": "site_survey",
			# A survey names its customer, so one is made from the lead first where the lead
			# has none yet - the same record Create customer makes - and the form opens with
			# both filled in.
			"prepare": "a3_sola.api.portal_chain.make_customer_from_lead",
			"prepare_note": "Makes the customer record from the lead first, if there is none yet.",
			"card_title": "name",
			"card_subtitle": "feasibility_status",
			"card_subtitle_label": "Feasibility",
			"map": {
				"lead": "name",
				"solar_consumer": "solar_consumer",
				"salutation": "salutation",
				"customer_name": ("lead_name", "company_name"),
				"contact_no": ("mobile_no", "phone"),
				"email_id": "email_id",
				"discom": "discom",
				"discom_section": "discom_section",
				"consumer_number": "consumer_number",
				"connection_type": "connection_type",
				"roof_type": "roof_type",
				"district": "district",
				"capacity_applied_kw": "approx_capacity_kw",
				"company": "company",
			},
		},
		{
			"key": "eligibility",
			"slug": "subsidy-eligibility",
			"doctype": "Subsidy Eligibility Check",
			"label": "Create subsidy eligibility check",
			"icon": "check",
			"card_title": "name",
			"card_subtitle": "overall_result",
			"card_subtitle_label": "Result",
			"map": {
				"lead": "name",
				"solar_consumer": "solar_consumer",
				"subsidy_scheme": "subsidy_scheme",
				"salutation": "salutation",
				"consumer_name": ("lead_name", "company_name"),
				"mobile_no": ("mobile_no", "phone"),
				"email_id": "email_id",
				"consumer_category": "consumer_category",
				"connection_type": "connection_type",
				"discom": "discom",
				"discom_section": "discom_section",
				"consumer_number": "consumer_number",
				"roof_type": "roof_type",
				"capacity_kw": "approx_capacity_kw",
				"avg_bill_amount": "avg_monthly_bill",
				"avg_monthly_units": "approx_consumption_units",
				"company": "company",
			},
		},
		{
			"key": "estimate",
			"slug": "design-estimates",
			"doctype": "Solar Design Estimate",
			"label": "Create design proposal",
			"icon": "pen",
			"card_title": "name",
			"card_subtitle": "binding_constraint",
			"card_subtitle_label": "Sized by",
			"map": {
				"lead": "name",
				"solar_consumer": "solar_consumer",
				"site_survey": "site_survey",
				"connection_type": "connection_type",
				"roof_type": "roof_type",
				"company": "company",
			},
			"upstream": {
				# What the customer's lead and survey already say about the plant.
				"subsidy_scheme": "Lead.subsidy_scheme",
				"building_type": "Site Survey.building_type",
				"system_type": "Site Survey.system_type",
				"subsidy_option": "Site Survey.subsidy_option",
			},
			"convert": {"building_type": {"Residential": "Residence Building", "Commercial": "Commercial Building"}},
		},
	],
	"Solar Consumer": [
		{
			"key": "survey",
			"slug": "site-surveys",
			"doctype": "Site Survey",
			"label": "Create site survey",
			"icon": "pin",
			"card_title": "name",
			"card_subtitle": "feasibility_status",
			"card_subtitle_label": "Feasibility",
			"map": {
				"solar_consumer": "name",
				"lead": "lead",
				"salutation": "salutation",
				"customer_name": "consumer_name",
				"discom": "discom",
				"discom_section": "discom_section",
				"roof_type": "roof_type",
				"total_roof_area_sqft": "approx_roof_area_sqft",
				"company": "company",
			},
		},
		# The consumer is the one record the whole job hangs off, so its page offers the
		# eligibility check and the design proposal as well as the survey that follows it.
		# The solar proposal is made from the eligibility check, not from here.
		# Everywhere else the chain stays linear; here a person picks up wherever the job
		# actually is, which is not always the next step in the sequence.
		{
			"key": "eligibility",
			"slug": "subsidy-eligibility",
			"doctype": "Subsidy Eligibility Check",
			"label": "Create subsidy eligibility check",
			"icon": "check",
			"card_title": "name",
			"card_subtitle": "overall_result",
			"card_subtitle_label": "Result",
			"map": {
				"solar_consumer": "name",
				"lead": "lead",
				"salutation": "salutation",
				"consumer_name": "consumer_name",
				"mobile_no": "mobile_no",
				"email_id": "email_id",
				"consumer_category": "consumer_category",
				"connection_type": "connection_type",
				"discom": "discom",
				"discom_section": "discom_section",
				"consumer_number": "consumer_number",
				"roof_type": "roof_type",
				"avg_bill_amount": "avg_bill_amount",
				"company": "company",
			},
		},
		{
			"key": "estimate",
			"slug": "design-estimates",
			"doctype": "Solar Design Estimate",
			"label": "Create design proposal",
			"icon": "pen",
			"card_title": "name",
			"card_subtitle": "binding_constraint",
			"card_subtitle_label": "Sized by",
			"map": {
				"solar_consumer": "name",
				"lead": "lead",
				"site_survey": "site_survey",
				"connection_type": "connection_type",
				"roof_type": "roof_type",
				"company": "company",
			},
			"upstream": {
				# What the customer's lead and survey already say about the plant.
				"subsidy_scheme": "Lead.subsidy_scheme",
				"building_type": "Site Survey.building_type",
				"system_type": "Site Survey.system_type",
				"subsidy_option": "Site Survey.subsidy_option",
			},
			"convert": {"building_type": {"Residential": "Residence Building", "Commercial": "Commercial Building"}},
		},
	],
	"Site Survey": [
		{
			"key": "estimate",
			"slug": "design-estimates",
			"doctype": "Solar Design Estimate",
			"label": "Create design proposal",
			"icon": "pen",
			"card_title": "name",
			"card_subtitle": "binding_constraint",
			"card_subtitle_label": "Sized by",
			"map": {
				"site_survey": "name",
				"solar_consumer": "solar_consumer",
				"lead": "lead",
				"roof_type": "roof_type",
				"additional_civil_cost": "additional_civil_cost",
				"company": "company",
				# The survey's own answers about the plant.
				"building_type": "building_type",
				"system_type": "system_type",
				"subsidy_option": "subsidy_option",
			},
			"upstream": {"subsidy_scheme": "Lead.subsidy_scheme"},
			"convert": {"building_type": {"Residential": "Residence Building", "Commercial": "Commercial Building"}},
		},
	],
	"Solar Design Estimate": [
		{
			"key": "eligibility",
			"slug": "subsidy-eligibility",
			"doctype": "Subsidy Eligibility Check",
			"label": "Create subsidy eligibility check",
			"icon": "check",
			"card_title": "name",
			"card_subtitle": "overall_result",
			"card_subtitle_label": "Result",
			"map": {
				"design_estimate": "name",
				"solar_consumer": "solar_consumer",
				"lead": "lead",
				"subsidy_scheme": "subsidy_scheme",
				"capacity_kw": "final_capacity_kw",
				"company": "company",
			},
		},
	],
	"Subsidy Eligibility Check": [
		{
			"key": "proposal",
			"slug": "proposals",
			"doctype": "Solar Proposal",
			"label": "Create solar proposal",
			"icon": "doc",
			"card_title": "name",
			"card_subtitle": "status",
			"card_subtitle_label": "Status",
			"map": {
				"solar_design_estimate": "design_estimate",
				"solar_consumer": "solar_consumer",
				"lead": "lead",
				"salutation": "salutation",
				"customer_name": "consumer_name",
				"mobile_no": "mobile_no",
				"email_id": "email_id",
				"company": "company",
			},
			"upstream": {
				"site_survey": ("Solar Design Estimate.site_survey", "Solar Consumer.site_survey"),
				"district": ("Solar Consumer.site_district", "Solar Consumer.permanent_district", "Lead.district"),
			},
		},
	],
	"Solar Proposal": [
		{
			"key": "quotation",
			"slug": "quotations",
			"doctype": "Quotation",
			"label": "Create quotation",
			"icon": "calc",
			"card_title": "name",
			"card_subtitle": "status",
			"card_subtitle_label": "Status",
			"map": {
				"solar_proposal": "name",
				"solar_consumer": "solar_consumer",
				"solar_design_estimate": "solar_design_estimate",
				"company": "company",
			},
			"upstream": {
				"solar_package": "Solar Design Estimate.solar_package",
				"territory": "Lead.territory",
				"source": "Lead.source",
			},
		},
	],
	"Quotation": [
		{
			"key": "sales-order",
			"slug": "sales-orders",
			"doctype": "Sales Order",
			"label": "Create sales order",
			"icon": "cart",
			# ERPNext already knows how to turn a quotation into an order, items, taxes
			# and all. Re-deriving that here would be a second, worse implementation of it.
			"via": "erpnext.selling.doctype.quotation.quotation.make_sales_order",
			# Opened as the create form, prefilled from the mapper, rather than saved
			# straight away: the order needs what the quotation cannot say (its delivery date).
			"form": True,
			"needs_submit": True,
			"needs_submit_note": "A sales order is raised from a submitted quotation, so submit this one first.",
			"child_link": {"doctype": "Sales Order Item", "field": "prevdoc_docname"},
			"card_title": "name",
			"card_subtitle": "status",
			"card_subtitle_label": "Status",
		},
	],
	"Sales Order": [
		{
			"key": "project",
			"slug": "projects",
			"doctype": "Solar Installation",
			"label": "Create project",
			"icon": "briefcase",
			# The handoff opens the job with its stages, billing plan and document register,
			# and is idempotent: an order that already has its project gets that one back.
			"make": "a3_sola.api.handoff.create_solar_installation",
			# Off for a tenant running CRM alone, which defers Operations.
			"needs_setting": "enable_phase2_handoff",
			"needs_submit": True,
			"needs_submit_note": "A project is opened from a submitted sales order, so submit this one first.",
			"kind_label": "Project",
			"card_title": "consumer_name",
			"card_subtitle": "status",
			"card_subtitle_label": "Status",
		},
		{
			"key": "delivery-note",
			"slug": "delivery-notes",
			"doctype": "Delivery Note",
			"label": "Create delivery note",
			"icon": "truck",
			# ERPNext's own mapper: the order's items still to deliver, rates and taxes. A note
			# cannot be saved without items, which the blank form has no way to add.
			"via": "erpnext.selling.doctype.sales_order.sales_order.make_delivery_note",
			"form": True,
			"needs_submit": True,
			"needs_submit_note": "A delivery note is raised from a submitted sales order, so submit this one first.",
			"child_link": {"doctype": "Delivery Note Item", "field": "against_sales_order"},
			"card_title": "name",
			"card_subtitle": "status",
			"card_subtitle_label": "Status",
		},
	],
}


def steps_of(doctype):
	return CHAIN.get(doctype, [])


def find_step(source_doctype, slug):
	"""The step leading from `source_doctype` to `slug`, or None.

	Called before any create-from write, so an unknown pairing is simply refused rather
	than being treated as a create with attacker-chosen field values.
	"""
	for step in steps_of(source_doctype):
		if step["slug"] == slug:
			return step
	return None


def _backlink_field(step, source_doctype):
	"""The Link field on the target that points back at the source, if any."""
	for df in frappe.get_meta(step["doctype"]).get_link_fields():
		if df.options == source_doctype:
			return df.fieldname
	return None


def find_target(step, doc):
	"""The record this step already produced, or None.

	Two ways round, because the link lives on whichever side the doctypes put it: a Lead
	names its consumer, while a proposal names the consumer it belongs to.
	"""
	link_field = step.get("link_field")
	if link_field and doc.meta.get_field(link_field):
		name = doc.get(link_field)
		if name and frappe.db.exists(step["doctype"], name):
			return name
		if name:
			return None

	child = step.get("child_link")
	if child:
		# ERPNext records a quotation on the order's item rows, not on the order itself.
		try:
			found = frappe.get_all(
				child["doctype"], filters={child["field"]: doc.name, "docstatus": ["<", 2]},
				pluck="parent", order_by="creation desc", limit_page_length=1,
			)
		except frappe.PermissionError:
			return None
		if found and frappe.db.exists(step["doctype"], found[0]):
			return found[0]
		return None

	field = _backlink_field(step, doc.doctype)
	if not field:
		return None
	try:
		found = frappe.get_all(
			step["doctype"], filters={field: doc.name}, pluck="name",
			order_by="creation desc", limit_page_length=1,
		)
	except frappe.PermissionError:
		return None
	return found[0] if found else None


def mapped_doc(step, source_doc):
	"""The new document as the step's ERPNext mapper builds it from `source_doc`, unsaved."""
	return frappe.get_attr(step["via"])(source_doc.name)


def mapped_values(step, doc):
	"""What carries across from the source record to the new one.

	Only fields the target actually has, and only values that are set - so a blank on the
	lead stays blank on the consumer rather than writing an empty string over a default.
	"""
	meta = frappe.get_meta(step["doctype"])
	out = {}
	if step.get("via") and not step.get("map"):
		# The mapper says what carries across: its header fields, set, for the form to show.
		mapped = mapped_doc(step, doc)
		for df in meta.fields:
			if df.fieldtype in frappe.model.table_fields or df.fieldtype in frappe.model.no_value_fields:
				continue
			value = mapped.get(df.fieldname)
			if value not in (None, "", 0):
				out[df.fieldname] = value
		return out
	for target_field, source in (step.get("map") or {}).items():
		df = meta.get_field(target_field)
		if not df and target_field != "name":
			continue
		sources = source if isinstance(source, tuple) else (source,)
		for source_field in sources:
			value = doc.name if source_field == "name" else doc.get(source_field)
			value = (step.get("convert") or {}).get(target_field, {}).get(value, value)
			if df and df.fieldtype == "Select" and value not in (df.options or "").split("\n"):
				continue  # a choice the new record does not offer
			if value not in (None, "", 0):
				out[target_field] = value
				break
	if step.get("upstream"):
		_fill_upstream(step, meta, doc, out)
	for target_field, value in (step.get("defaults") or {}).items():
		if meta.get_field(target_field) and not out.get(target_field):
			out[target_field] = value
	return out


#: How a record names the customer's other records: {doctype: (fields that may hold it)}.
UPSTREAM = {
	"Solar Consumer": ("solar_consumer",),
	"Lead": ("lead",),
	"Site Survey": ("site_survey",),
	"Solar Design Estimate": ("solar_design_estimate", "design_estimate"),
}


#: Fields that link an Indian District record.
DISTRICT_SOURCES = ("Solar Consumer.site_district", "Solar Consumer.permanent_district", "Lead.district")


def _related(doc, out):
	"""The customer's records the new one belongs to - its lead, customer, survey and design -
	as the source and the values carried so far name them, each read only where the person may."""
	found = {doc.doctype: doc}
	queue = [out, doc]
	while queue:
		holder = queue.pop(0)
		for doctype, fields in UPSTREAM.items():
			if doctype in found:
				continue
			name = next((holder.get(f) for f in fields if holder.get(f)), None)
			if name and frappe.db.exists(doctype, name) and frappe.has_permission(doctype, "read", name):
				found[doctype] = frappe.get_doc(doctype, name)
				queue.append(found[doctype])
	return found


def _fill_upstream(step, meta, doc, out):
	"""Each `upstream` field the map left blank, from the first of the customer's records that has it."""
	related = None
	for target_field, sources in step["upstream"].items():
		df = meta.get_field(target_field)
		if not df or out.get(target_field) not in (None, "", 0):
			continue
		if related is None:
			related = _related(doc, out)
		for source in sources if isinstance(sources, tuple) else (sources,):
			doctype, field = source.split(".", 1)
			value = related[doctype].get(field) if doctype in related else None
			value = (step.get("convert") or {}).get(target_field, {}).get(value, value)
			if df.fieldtype == "Select" and value not in (df.options or "").split("\n"):
				continue
			if value and df.fieldtype == "Data" and source in DISTRICT_SOURCES:
				# A district typed as text is its name ("Ernakulam"), not its record's ("Ernakulam, Kerala").
				value = frappe.db.get_value("Indian District", value, "district_name") or value
			if value not in (None, "", 0):
				out[target_field] = value
				break


def make_customer_from_lead(lead):
	"""The customer, made from the lead as the step maps it, and its name - to be opened in
	its edit form and finished there. What the lead does not have yet (the consumer number,
	read later from the KSEB bill) is asked for when that form is saved, so it is not asked
	for here; a lead without a DISCOM is taken to be KSEB's. A lead that already has its
	customer gets that one back."""
	from a3_sola.api.kseb_bill import kseb_discom

	if lead.get("solar_consumer") and frappe.db.exists("Solar Consumer", lead.solar_consumer):
		return lead.solar_consumer
	step = find_step("Lead", "consumers")
	doc = frappe.new_doc("Solar Consumer")
	doc.update(mapped_values(step, lead))
	if not doc.get("company"):
		doc.company = frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")
	if not doc.get("discom"):
		doc.discom = kseb_discom(doc.company)
	doc.flags.ignore_mandatory = True
	doc.insert()
	link_back(step, lead, doc.name)
	return doc.name


def _card(step, target_name):
	"""The card shown in place of the button once the step is done."""
	doctype = step["doctype"]
	fields = [f for f in (step.get("card_title"), step.get("card_subtitle")) if f and f != "name"]
	values = {}
	if fields:
		values = frappe.db.get_value(doctype, target_name, fields, as_dict=True) or {}

	def pick(key):
		field = step.get(key)
		if not field:
			return ""
		return target_name if field == "name" else (values.get(field) or "")

	return {
		"name": target_name,
		# The card names the kind of document as well as the document, so a person
		# scanning a record's next steps can tell a quotation from a sales order without
		# recognising the numbering series.
		"doctype_label": _(step.get("kind_label") or doctype),
		"title": pick("card_title") or target_name,
		"subtitle": pick("card_subtitle"),
		"subtitle_label": step.get("card_subtitle_label", ""),
		"route": "/a3solaportal/{0}/{1}".format(step["slug"], frappe.utils.quote(target_name)),
	}


def steps_for(doc):
	"""Every step from this record, each either an offer to create or the card it became.

	`done` steps show the record they produced. A step whose prerequisite is unmet is
	offered but disabled, so a person can see what comes next before it is reachable.
	"""
	out = []
	done_keys, submitted_keys = set(), set()
	for step in steps_of(doc.doctype):
		if not frappe.db.exists("DocType", step["doctype"]):
			continue
		if step.get("needs_setting") and not get_value(step["needs_setting"]):
			continue
		target = find_target(step, doc)
		if target:
			done_keys.add(step["key"])
			if frappe.utils.cint(frappe.db.get_value(step["doctype"], target, "docstatus")) == 1:
				submitted_keys.add(step["key"])

		blocked_by = step.get("requires")
		blocked = bool(blocked_by) and blocked_by not in (submitted_keys if step.get("requires_submitted") else done_keys)
		note = step.get("requires_note", "") if blocked else step.get("prepare_note", "")
		# A mapper reads a submitted document. Offering the step on a draft would only
		# produce an error on the other side, so it is shown disabled with the reason.
		if step.get("needs_submit") and frappe.utils.cint(doc.get("docstatus")) != 1:
			blocked = True
			note = step.get("needs_submit_note", "")

		can_create = frappe.has_permission(step["doctype"], "create") \
			and not partner_scope.dealer_refused(step["doctype"], "create", company=doc.get("company"))
		# A partner is not offered staff-only steps at all; staff still see why they can't.
		if not target and not can_create and partner_scope.is_partner():
			continue

		out.append({
			"key": step["key"],
			"slug": step["slug"],
			"label": step["label"],
			"icon": step["icon"],
			"doctype": step["doctype"],
			"doctype_label": _(step["doctype"]),
			"done": bool(target),
			"card": _card(step, target) if target else None,
			"blocked": blocked and not target,
			"note": note if not target else "",
			"can_create": can_create,
			# A mapped step is a write, so it is posted rather than followed as a link.
			"posts": bool(step.get("make") or step.get("prepare")) or (bool(step.get("via")) and not step.get("form")),
			"create_route": "/a3solaportal/{0}/new?source_dt={1}&source={2}".format(
				step["slug"], frappe.utils.quote(doc.doctype), frappe.utils.quote(doc.name)
			),
		})
	return out


def link_back(step, source_doc, target_name):
	"""Record the new document on the source, where the link lives on that side.

	`db_set` rather than `save`, because this is a pointer being recorded and not an edit
	the person made - it must not re-run the source's validation or bump its modified
	timestamp under them. The caller has already checked write permission.
	"""
	link_field = step.get("link_field")
	if not link_field or not source_doc.meta.get_field(link_field):
		return
	if source_doc.get(link_field):
		frappe.throw(
			_("{0} already has a {1}.").format(source_doc.name, step["doctype"]),
			frappe.ValidationError,
		)
	source_doc.db_set(link_field, target_name, update_modified=False)
