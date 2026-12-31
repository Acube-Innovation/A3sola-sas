# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Portal list of Solar Consumers.

A bespoke list rather than the metadata-driven one, because the columns are not one field
each: the customer column carries three ways to reach a person, and the category column
carries what the lead said alongside what the consumer says. The generic list renders a
field per cell, which is right for most collections and wrong for this one.

Every linked record on the page - customer, lead, scheme, roof type, DISCOM, section - is
resolved in one query per doctype rather than one per row, so the page costs the same
whether it shows five consumers or a hundred.
"""

import frappe

from a3_sola.api import assignments
from a3_sola.www.a3solaportal import fill_shell, require_login
from a3_sola.www.a3solaportal.collections import get_collection, initials, record_route

no_cache = 1

SLUG = "consumers"
LIMIT = 100

STATUSES = ("New", "Surveyed", "Designed", "Proposed", "Quoted", "Converted", "Dropped")
#: The list's tabs, by whose the customer is: the company's own, or a dealer's (Dealer).
SCOPES = {"ours": {"dealer": ["is", "not set"]}, "dealers": {"dealer": ["is", "set"]}}


def _count(filters, or_filters):
	"""How many customers the user may see under these filters."""
	rows = frappe.get_list("Solar Consumer", fields=["count(name) as n"], filters=filters, or_filters=or_filters,
		limit_page_length=0)
	return rows[0].n if rows else 0


def _with_leads(filters, lead_filters):
	"""These filters, narrowed to the customers whose lead matches `lead_filters` - the event and
	the follow-up stage are the lead's. A copy; the user's own permissions still decide the rows."""
	if not lead_filters:
		return filters
	leads = frappe.get_all("Lead", filters=lead_filters, pluck="name", limit_page_length=0)
	return {**filters, "lead": ["in", leads or [""]]}


def _dealer_options(filters):
	"""The dealers with customers the user may see, by name, each with how many."""
	rows = frappe.get_list("Solar Consumer", fields=["dealer", "count(name) as n"],
		filters={**filters, "dealer": ["is", "set"]}, group_by="dealer", limit_page_length=0)
	names = _titles("User", {r.dealer for r in rows}, "full_name")
	return sorted(({"value": r.dealer, "label": names.get(r.dealer) or r.dealer, "count": r.n} for r in rows),
		key=lambda d: d["label"].lower())


def _event_options():
	"""The events whose leads became customers the user may see, newest first, with how many."""
	leads = frappe.get_list("Solar Consumer", filters={"lead": ["is", "set"]}, pluck="lead", limit_page_length=0)
	if not leads:
		return []
	rows = frappe.get_all("Lead", filters={"name": ["in", leads], "a3s_event": ["is", "set"]},
		fields=["a3s_event", "count(name) as n"], group_by="a3s_event")
	if not rows:
		return []
	events = {e.name: e for e in frappe.get_all("Solar Event", filters={"name": ["in", [r.a3s_event for r in rows]]},
		fields=["name", "event_name", "start_date"])}
	out = [{"value": r.a3s_event, "label": events[r.a3s_event].event_name if r.a3s_event in events else r.a3s_event,
		"count": r.n, "start": str(events[r.a3s_event].start_date or "") if r.a3s_event in events else ""} for r in rows]
	return sorted(out, key=lambda e: e["start"], reverse=True)


def _titles(doctype, ids, field):
	"""id -> title for one doctype, in a single query."""
	ids = {i for i in ids if i}
	if not ids:
		return {}
	rows = frappe.get_all(doctype, filters={"name": ("in", list(ids))},
	                      fields=["name", field], limit_page_length=0)
	return {r["name"]: r.get(field) or r["name"] for r in rows}


def _pipeline_stages(rows, routes=None):
	"""The furthest workflow record reached by each listed consumer. `routes`, when given, is
	filled with that record's portal page, so the list's stage can open it."""
	routes = {} if routes is None else routes
	consumer_names = [r.name for r in rows]
	stages = {name: "Customer Created" for name in consumer_names}
	if not consumer_names:
		return stages

	quotations = []
	for doctype, label, slug in (
		("Site Survey", "Site Survey", "site-surveys"),
		("Solar Design Estimate", "Design Proposal", "design-estimates"),
		("Subsidy Eligibility Check", "Eligibility Check", "subsidy-eligibility"),
		("Solar Proposal", "Solar Proposal", "proposals"),
		("Quotation", "Quotation", "quotations"),
	):
		records = frappe.get_all(doctype,
			filters={"solar_consumer": ("in", consumer_names), "docstatus": ("<", 2)},
			fields=["name", "solar_consumer"], order_by="creation desc", limit_page_length=0)
		for record in reversed(records):  # newest last, so its route is the one kept
			stages[record.solar_consumer] = label
			routes[record.solar_consumer] = record_route(slug, record.name)
		if doctype == "Quotation":
			quotations = records

	if quotations:
		consumer_by_quotation = {q.name: q.solar_consumer for q in quotations}
		order_items = frappe.get_all("Sales Order Item",
			filters={"parenttype": "Sales Order", "prevdoc_docname": ("in", list(consumer_by_quotation))},
			fields=["parent", "prevdoc_docname"], limit_page_length=0)
		if order_items:
			orders = frappe.get_all("Sales Order",
				filters={"name": ("in", list({item.parent for item in order_items})), "docstatus": ("<", 2)},
				fields=["name"], limit_page_length=0)
			active_orders = {order.name for order in orders}
			for item in order_items:
				if item.parent in active_orders:
					stages[consumer_by_quotation[item.prevdoc_docname]] = "Sales Order"
					routes[consumer_by_quotation[item.prevdoc_docname]] = record_route("sales-orders", item.parent)

	projects = frappe.get_all("Solar Installation",
		filters={"solar_consumer": ("in", consumer_names), "docstatus": ("<", 2)},
		fields=["name", "solar_consumer"], limit_page_length=0)
	for project in projects:
		stages[project.solar_consumer] = "Project"
		routes[project.solar_consumer] = record_route("projects", project.name)

	return stages


def get_context(context):
	require_login("/a3solaportal/" + SLUG)
	cfg = get_collection(SLUG)
	fill_shell(
		context,
		active_route="/a3solaportal/" + SLUG,
		page_title=cfg["title"],
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": cfg["title"]}],
	)

	from a3_sola.api.partner_scope import is_partner
	from a3_sola.www.a3solaportal.leads.index import STAGE_KEYS

	q = (frappe.form_dict.get("q") or "").strip()
	status = (frappe.form_dict.get("status") or "").strip()
	# Follow Up ticked: each row shows its lead's outreach stage and next follow-up, as on Leads.
	followup = (frappe.form_dict.get("followup") or "") == "1"

	filters = {}
	if status in STATUSES:
		filters["status"] = status

	or_filters = None
	if q:
		like = f"%{q}%"
		or_filters = [
			["consumer_name", "like", like], ["consumer_number", "like", like],
			["mobile_no", "like", like], ["email_id", "like", like], ["name", "like", like],
		]

	# One event's customers (their lead came from it).
	context.event_options = _event_options()
	event = (frappe.form_dict.get("event") or "").strip()
	context.event_filter = event if any(e["value"] == event for e in context.event_options) else ""
	lead_filters = {"a3s_event": context.event_filter} if context.event_filter else {}

	# Whose customers: all, the company's own, or the dealers'. A dealer sees only his own, so no tabs.
	context.show_scope = not is_partner()
	scope = (frappe.form_dict.get("scope") or "").strip()
	scope = scope if context.show_scope and scope in SCOPES else ""
	context.scope = scope
	if context.show_scope:
		base = _with_leads(filters, lead_filters)
		context.scope_counts = {key: _count({**base, **cond}, or_filters) for key, cond in SCOPES.items()}
		context.scope_counts[""] = _count(base, or_filters)
		filters.update(SCOPES.get(scope, {}))
	context.dealer_options, context.dealer_filter = [], ""
	if scope == "dealers":
		context.dealer_options = _dealer_options(_with_leads(filters, lead_filters))
		dealer = (frappe.form_dict.get("dealer") or "").strip()
		if any(d["value"] == dealer for d in context.dealer_options):
			context.dealer_filter = dealer
			filters["dealer"] = dealer

	# The follow-up legend filters by the lead's stage; its counts are taken before the stage is applied.
	context.stage_filter, context.stage_legend = "", []
	if followup:
		stage = (frappe.form_dict.get("stage") or "").strip()
		context.stage_filter = stage if stage in STAGE_KEYS else ""
		context.stage_legend = [{"label": label, "key": key,
			"count": _count(_with_leads(filters, {**lead_filters, "outreach_stage": label}), or_filters)}
			for label, key in STAGE_KEYS.items()]
		if context.stage_filter:
			lead_filters["outreach_stage"] = context.stage_filter
	filters = _with_leads(filters, lead_filters)

	rows = frappe.get_list(
		"Solar Consumer",
		fields=[
			"name", "consumer_name", "consumer_photo", "consumer_number",
			"customer", "email_id", "mobile_no",
			"lead", "consumer_category", "roof_type",
			"discom", "discom_section", "status", "dealer",
		],
		filters=filters, or_filters=or_filters,
		order_by="modified desc", limit_page_length=LIMIT,
	)
	stage_routes = {}
	pipeline_stages = _pipeline_stages(rows, stage_routes)

	# The scheme is the lead's, so the leads on this page are read once and their schemes
	# resolved from that - two queries, not two per row.
	lead_ids = {r.lead for r in rows if r.lead}
	leads = {}
	if lead_ids:
		leads = {
			l["name"]: l for l in frappe.get_all(
				"Lead", filters={"name": ("in", list(lead_ids))},
				fields=["name", "subsidy_scheme", "outreach_stage", "next_followup_date", "followup_status", "a3s_callback_at"],
				limit_page_length=0,
			)
		}
	schemes = _titles("Subsidy Scheme", {l.get("subsidy_scheme") for l in leads.values()}, "scheme_name")
	customers = _titles("Customer", {r.customer for r in rows}, "customer_name")
	roofs = _titles("Roof Type", {r.roof_type for r in rows}, "roof_type")
	discoms = _titles("DISCOM", {r.discom for r in rows}, "discom_name")
	sections = _titles("DISCOM Section", {r.discom_section for r in rows}, "section_name")

	# Who each consumer sits with, for the status column. One query for the page.
	todos = frappe.get_all(
		"ToDo",
		filters={"reference_type": "Solar Consumer",
		         "reference_name": ("in", [r.name for r in rows] or [""]),
		         "status": ("!=", "Cancelled")},
		fields=["name", "reference_name", "allocated_to", "creation"],
		order_by="creation asc", limit_page_length=0, ignore_permissions=True,
	)
	latest = {t.reference_name: t for t in todos}
	people = _titles("User", {t.allocated_to for t in latest.values()} | {r.dealer for r in rows}, "full_name")

	for r in rows:
		r["route"] = record_route(SLUG, r.name)
		r["initials"] = initials(r.consumer_name or r.name)
		r["customer_name"] = customers.get(r.customer) or ""
		r["lead_route"] = "/a3solaportal/leads/{0}".format(frappe.utils.quote(r.lead)) if r.lead else ""
		lead = leads.get(r.lead) or {}
		r["scheme_name"] = schemes.get(lead.get("subsidy_scheme")) or ""
		r["roof_name"] = roofs.get(r.roof_type) or ""
		r["discom_name"] = discoms.get(r.discom) or ""
		r["section_name"] = sections.get(r.discom_section) or ""
		r["status_slug"] = (r.status or "").lower().replace(" ", "-")
		r["pipeline_stage"] = pipeline_stages.get(r.name, "Customer Created")
		r["stage_route"] = stage_routes.get(r.name)
		# A partner's customers are all his own: no Dealer badge.
		r["dealer_name"] = (people.get(r.dealer) or r.dealer) if r.dealer and context.show_scope else ""
		# The follow-up view: where the lead is on the cadence, and when it is next followed up.
		r["outreach_stage"] = lead.get("outreach_stage") or ""
		r["stage_key"] = STAGE_KEYS.get(r["outreach_stage"], "")
		r["next_followup"] = frappe.utils.format_date(lead.get("next_followup_date"), "medium") \
			if lead.get("next_followup_date") else ""
		if lead.get("a3s_callback_at"):
			r["next_followup"] = frappe.utils.format_datetime(lead["a3s_callback_at"], "d MMM, h:mm a")
		r["followup_due"] = lead.get("followup_status") == "FOLLOW UP DUE"
		todo = latest.get(r.name)
		r["assigned_to"] = (people.get(todo.allocated_to) or todo.allocated_to) if todo else ""
		r["assigned_todo"] = todo.name if todo else ""
		# A number is dialled, not read, so it is offered as a call.
		r["tel"] = "".join(c for c in (r.mobile_no or "") if c.isdigit() or c == "+")

	context.collection = {**cfg, "slug": SLUG}
	context.rows = rows
	context.total = len(rows)
	context.limit = LIMIT
	context.q = q
	context.status = status
	context.statuses = STATUSES
	context.followup_view = followup
	context.csrf_token = frappe.sessions.get_csrf_token()
	# A list runs the full width of the page.
	context.main_wide = True
	return context
