# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Lead report: of the leads that came in between two dates, how many are pending, lost or
converted, and how many got a proposal, a quotation and a sales order.

The leads are read with `frappe.get_list`, so a person's report counts only the leads they
may see. The papers are found through those leads only, so nothing wider is counted."""

import frappe
from frappe.utils import add_days, get_first_day, getdate, today

from a3_sola.api.outreach import TERMINAL_LEAD_STATUS
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1

WON = "Converted / Won"
#: Closed without a sale: the solar status's terminal ones bar Won, and ERPNext's own.
LOST = (set(TERMINAL_LEAD_STATUS) - {WON}) | {"Do Not Contact", "Lost Quotation"}


def outcome(lead):
	"""'converted', 'lost' or 'pending'. A lead that became a customer is converted whatever
	its status says later."""
	if lead.get("solar_consumer") or lead.get("status") == "Converted" or lead.get("solar_lead_status") == WON:
		return "converted"
	if lead.get("solar_lead_status") in LOST or lead.get("status") in LOST:
		return "lost"
	return "pending"


def _date(value, default):
	try:
		return getdate(value) if value else default
	except Exception:
		return default


COLS = ("total", "pending", "lost", "converted", "proposal", "quotation", "order")


def lead_funnel(from_date, to_date):
	"""Counts for the leads created from `from_date` to `to_date`, both days included: the
	totals, then the same counts by lead owner and by source, most leads first."""
	# shortcut: every lead of the range is loaded and its names passed to "in" filters; fine for
	# thousands, move to SQL joins if a range ever holds tens of thousands.
	# Dealer is a custom field: asked for only where the site has it.
	dealer_field = ["a3s_dealer"] if frappe.get_meta("Lead").has_field("a3s_dealer") else []
	leads = frappe.get_list("Lead", filters={"creation": ["between", [from_date, to_date]]},
		fields=["name", "status", "solar_lead_status", "solar_consumer", "customer", "lead_owner", "owner", "source"] + dealer_field,
		limit_page_length=0)
	counts, owners, sources, dealers = dict.fromkeys(COLS, 0), {}, {}, {}
	if not leads:
		return counts, [], [], []

	# Each lead's keys on the papers: itself, its customer record(s) and its ERPNext customer(s).
	names = [l.name for l in leads]
	keys = {l.name: {l.name, l.solar_consumer, l.customer} for l in leads}
	for c in frappe.get_all("Solar Consumer", filters={"lead": ["in", names]}, fields=["name", "lead", "customer"]):
		keys[c.lead] |= {c.name, c.customer}
	consumers = frappe.get_all("Solar Consumer", filters={"name": ["in", [l.solar_consumer for l in leads if l.solar_consumer]]},
		fields=["name", "customer"])
	customer_of = {c.name: c.customer for c in consumers}
	for l in leads:
		keys[l.name].add(customer_of.get(l.solar_consumer))
		keys[l.name].discard(None)
		keys[l.name].discard("")
	every = list(set().union(*keys.values()))

	def reached(doctype, fields, filters):
		rows = frappe.get_all(doctype, filters=filters, or_filters=[[f, "in", every] for f in fields], fields=fields)
		return {r.get(f) for r in rows for f in fields}

	hits = {
		"proposal": reached("Solar Proposal", ["lead", "solar_consumer"], {"docstatus": ["!=", 2]}),
		# Sent means submitted: a draft has not gone to the customer.
		"quotation": reached("Quotation", ["party_name", "solar_consumer"], {"docstatus": 1}),
		"order": reached("Sales Order", ["customer"], {"docstatus": 1}),
	}
	for l in leads:
		flags = ["total", outcome(l)] + [k for k, hit in hits.items() if keys[l.name] & hit]
		# A lead with no Lead Owner is counted under whoever made the record.
		for bucket in (counts, owners.setdefault(l.lead_owner or l.owner, dict.fromkeys(COLS, 0)),
				sources.setdefault(l.source or "", dict.fromkeys(COLS, 0)),
				dealers.setdefault(l.get("a3s_dealer") or "", dict.fromkeys(COLS, 0))):
			for f in flags:
				bucket[f] += 1

	full = dict(frappe.get_all("User", filters={"name": ["in", list(owners) + list(dealers)]}, fields=["name", "full_name"], as_list=True))

	def rows(groups, label):
		return sorted(({"label": label(k), **v} for k, v in groups.items()), key=lambda r: (-r["total"], r["label"].lower()))

	return (counts, rows(owners, lambda k: full.get(k) or k), rows(sources, lambda k: k or "No source"),
		rows(dealers, lambda k: (full.get(k) or k) if k else "Our leads (no dealer)"))


def get_context(context):
	require_login("/a3solaportal/leads/report")
	fill_shell(
		context,
		active_route="/a3solaportal/leads",
		page_title="Lead report",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Leads", "href": "/a3solaportal/leads"},
			{"label": "Report"}],
	)
	to_date = _date(frappe.form_dict.get("to_date"), getdate(today()))
	from_date = _date(frappe.form_dict.get("from_date"), get_first_day(to_date))
	if from_date > to_date:
		from_date, to_date = to_date, from_date
	context.from_date, context.to_date = str(from_date), str(to_date)
	# Quick ranges, as links.
	now = getdate(today())
	context.ranges = [
		{"label": "This month", "from": str(get_first_day(now)), "to": str(now)},
		{"label": "Last month", "from": str(get_first_day(add_days(get_first_day(now), -1))), "to": str(add_days(get_first_day(now), -1))},
		{"label": "Last 90 days", "from": str(add_days(now, -89)), "to": str(now)},
	]

	c, by_owner, by_source, by_dealer = lead_funnel(from_date, to_date)
	context.counts = c
	context.breakdowns = [{"title": "By lead owner", "head": "Lead owner", "rows": by_owner},
		{"title": "By source", "head": "Source", "rows": by_source}]
	# By dealer: for staff, and only when some lead of the range is a dealer's. A dealer sees only his own.
	from a3_sola.api.partner_scope import is_partner

	if not is_partner() and any(r["label"] != "Our leads (no dealer)" for r in by_dealer):
		context.breakdowns.append({"title": "By dealer", "head": "Dealer", "rows": by_dealer})

	def pct(n):
		return "{0:.0f}%".format(n * 100.0 / c["total"]) if c["total"] else "—"

	context.stats = [
		{"label": "Leads", "value": c["total"], "note": "came in", "ic": "lead", "tone": "sky"},
		{"label": "Pending", "value": c["pending"], "note": pct(c["pending"]) + " still open", "ic": "inbox", "tone": "amber"},
		{"label": "Converted", "value": c["converted"], "note": pct(c["converted"]) + " became customers", "ic": "clipboard", "tone": "green"},
		{"label": "Lost", "value": c["lost"], "note": pct(c["lost"]) + " closed without a sale", "ic": "alert", "tone": "red"},
	]
	context.stages = [
		{"label": "Converted to customer", "n": c["converted"], "pct": pct(c["converted"])},
		{"label": "Proposal made", "n": c["proposal"], "pct": pct(c["proposal"])},
		{"label": "Quotation sent", "n": c["quotation"], "pct": pct(c["quotation"])},
		{"label": "Sales order created", "n": c["order"], "pct": pct(c["order"])},
	]
	return context
