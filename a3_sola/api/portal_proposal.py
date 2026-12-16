# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The portal's proposal: made and saved again from a design estimate's builder, and the
older proposal page (new and edit) laid out as the desk form is.

The Solar Design Proposal page lists the proposals; each is made on its design estimate's
page - the details, then the system and commercials of each option, then the Proposal tab
(`proposal_state`, `save_from_estimate`): the proposal's first page, with the saved options
as its estimates, the recommended one the base. An estimate not yet made into a proposal is
listed beside them (`unproposed_estimates`).

The proposal page proper asks for the lead first; its consumer, latest site survey, customer
and site details and every design estimate it has are filled in from it, by the same helpers
the desk form calls (`proposal_defaults_for`, `lead_estimates`). Design Comparison shows
those estimates compared, from `proposal_comparison`. Saving sends only what a person
chooses - the fields below and the estimates in order - and the proposal's own `validate`
works out the rest: the base estimate, the row totals, the offer and the register.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, format_date, today

from a3_sola.api.portal_fields import link_choices, link_title
from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import (
	SITE_FIELDS, lead_estimates, proposal_defaults_for,
)
from a3_sola.www.a3solaportal import fill_shell
from a3_sola.www.a3solaportal.collections import load_record, record_route

SLUG = "proposals"
DOCTYPE = "Solar Proposal"

#: The fields a person sets, by section of the desk form's first tab.
PROPOSAL_FOR = ("lead", "solar_consumer", "site_survey", "proposal_date")
CUSTOMER = ("salutation", "customer_name", "mobile_no", "email_id", "location", "district")
LETTER = ("remarks",)
EDITABLE = PROPOSAL_FOR + CUSTOMER + LETTER
#: Site & Connection shows these as the lead gives them; links read by their title.
SITE_LINKS = {"tariff_code": "KSEB Tariff Category", "discom": "DISCOM", "discom_section": "DISCOM Section"}


# ------------------------------------------------------------------ page
def page_context(context, name=None):
	"""Context for proposals/new (no `name`) and proposals/<name>/edit."""
	doc = _load_for_edit(name) if name else None
	if not doc:
		frappe.has_permission(DOCTYPE, "create", throw=True)
	title = doc.name if doc else _("New proposal")
	crumbs = [
		{"label": "Home", "href": "/a3solaportal/dashboard"},
		{"label": "Solar Design Proposal", "href": "/a3solaportal/" + SLUG},
	]
	if doc:
		crumbs.append({"label": doc.name, "href": record_route(SLUG, doc.name)})
	crumbs.append({"label": "Edit" if doc else "New"})
	fill_shell(context, active_route="/a3solaportal/" + SLUG, page_title=title, crumbs=crumbs)

	source = _source_estimate()
	if doc:
		values = {f: doc.get(f) for f in EDITABLE}
		state = {
			"site": _site(doc),
			"rows": estimate_rows([r.solar_design_estimate for r in doc.design_estimates]),
			"available": estimate_rows(lead_estimates(doc.lead, doc.solar_consumer)),
			"existing": None,
		}
		# Opened from a design estimate of this lead: it is added as the next option.
		if source and not any(r["name"] == source for r in state["rows"]):
			state["rows"] += [r for r in state["available"] if r["name"] == source]
	else:
		lead = _preset_lead()
		# Opened from a design estimate: its consumer, not only the lead's, and that
		# estimate as the base option - the lead's other estimates stay on offer below.
		consumer, survey = frappe.db.get_value("Solar Design Estimate", source, ["solar_consumer", "site_survey"]) if source else (None, None)
		state = lead_details(lead, consumer) if lead else {"values": {}, "site": _site({}), "rows": [], "available": [], "existing": None}
		if source:
			state["rows"] = [r for r in state["rows"] if r["name"] == source] or estimate_rows([source])
			if survey and lead:
				state["values"]["site_survey"] = survey  # the survey the estimate was designed on
		values = dict(state.pop("values", {}) or {}, lead=lead or "")
	values["proposal_date"] = str(values.get("proposal_date") or today())

	context.record_name = doc.name if doc else ""
	context.issued = bool(doc and doc.docstatus == 1)
	context.next_version = ((doc.versions[-1].version_no if doc.versions else 0) + 1) if doc else 0
	context.has_versions = bool(doc and doc.versions)
	context.title = title
	context.view_route = record_route(SLUG, doc.name) if doc else ""
	context.cancel_route = context.view_route or "/a3solaportal/" + SLUG
	context.sections = _sections(values)
	context.state_json = frappe.as_json(state)
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _load_for_edit(name):
	"""The proposal to edit: a draft, or one already submitted - a proposal is revised after
	it is issued, as a new version. A cancelled one has been replaced and is not edited."""
	if not name or not frappe.db.exists(DOCTYPE, name):
		raise frappe.DoesNotExistError(_("That record does not exist."))
	doc = frappe.get_doc(DOCTYPE, name)
	doc.check_permission("write")
	if doc.docstatus == 2:
		frappe.throw(_("{0} was cancelled; edit its amendment instead.").format(name), frappe.PermissionError)
	return doc


def _source_estimate():
	"""The design estimate the page was opened from (?source_dt=Solar Design Estimate&source=), if readable."""
	form = frappe.form_dict
	if (form.get("source_dt") or "").strip() != "Solar Design Estimate":
		return None
	name = (form.get("source") or "").strip()
	if not name or not frappe.db.exists("Solar Design Estimate", name) \
			or not frappe.has_permission("Solar Design Estimate", "read", name):
		return None
	return name


def _preset_lead():
	"""The lead the page opens on: ?lead=, or the lead of the record it was opened from."""
	form = frappe.form_dict
	lead = (form.get("lead") or "").strip()
	source_dt, source = (form.get("source_dt") or "").strip(), (form.get("source") or "").strip()
	if not lead and source_dt == "Lead":
		lead = source
	elif not lead and source_dt and source and frappe.db.exists(source_dt, source) \
			and frappe.has_permission(source_dt, "read", source):
		meta = frappe.get_meta(source_dt)
		if meta.has_field("lead"):
			lead = frappe.db.get_value(source_dt, source, "lead") or ""
		if not lead and meta.has_field("solar_consumer"):
			consumer = frappe.db.get_value(source_dt, source, "solar_consumer")
			lead = frappe.db.get_value("Solar Consumer", consumer, "lead") if consumer else ""
	return lead if lead and frappe.db.exists("Lead", lead) and frappe.has_permission("Lead", "read", lead) else ""


def _sections(values):
	"""Proposal For and Customer as field specs, valued from `values`."""
	meta = frappe.get_meta(DOCTYPE)

	def spec(fieldname):
		df = meta.get_field(fieldname)
		value = values.get(fieldname) or ""
		out = {"fieldname": fieldname, "label": _(df.label), "reqd": bool(df.reqd), "value": str(value),
			"input": {"Link": "select", "Date": "date", "Small Text": "textarea"}.get(df.fieldtype, "text"),
			"hint": _(df.description) if df.description else ""}
		if df.fieldname == "email_id":
			out["input"] = "email"
		if df.fieldtype == "Link":
			choices = _choices(df.options)
			if value and not any(c["value"] == value for c in choices):
				choices.insert(0, {"value": value, "label": link_title(df.options, value)})
			out["options"] = [{"value": "", "label": "—"}] + choices
			out["searchable"] = df.options != "Salutation"
		return out

	return [
		{"title": _("Proposal For"), "fields": [spec(f) for f in PROPOSAL_FOR],
		 "note": _("Choose the lead first: its customer, latest site survey and design estimates are filled in from it.")},
		{"title": _("Customer"), "fields": [spec(f) for f in CUSTOMER],
		 "note": _("Filled from the lead, its customer and site survey.")},
		{"title": _("Covering Letter"), "fields": [spec(f) for f in LETTER], "wide": True,
		 "note": _("The letter lists each design estimate as a point. Anything typed here follows them, one point per line.")},
	]


def _choices(doctype):
	"""Link choices, with what lets the page narrow them: a consumer's lead, a survey's consumer."""
	if doctype == "Solar Consumer":
		rows = frappe.get_list("Solar Consumer", fields=["name", "consumer_name", "lead"], order_by="modified desc", limit_page_length=500)
		leads = {r.name: r.lead for r in rows}
		for lead, consumer in frappe.get_all("Lead", fields=["name", "solar_consumer"],
				filters={"solar_consumer": ["in", list(leads) or [""]]}, as_list=True):
			leads[consumer] = leads.get(consumer) or lead
		return [{"value": r.name, "label": r.consumer_name or r.name, "lead": leads.get(r.name) or ""} for r in rows]
	if doctype == "Site Survey":
		rows = frappe.get_list("Site Survey", fields=["name", "customer_name", "solar_consumer"],
			filters={"docstatus": ["<", 2]}, order_by="creation desc", limit_page_length=500)
		return [{"value": r.name, "label": r.customer_name or r.name, "consumer": r.solar_consumer or "",
			"show_id": bool(r.customer_name)} for r in rows]
	return link_choices(doctype)


def _site(source):
	"""Site & Connection as [{fieldname, label, value}] in the desk form's order, links by title."""
	meta = frappe.get_meta(DOCTYPE)
	out = []
	for fieldname in SITE_FIELDS:
		value = (source or {}).get(fieldname)
		if value and fieldname in SITE_LINKS:
			value = link_title(SITE_LINKS[fieldname], value)
		out.append({"fieldname": fieldname, "label": _(meta.get_field(fieldname).label), "value": value or ""})
	return out


def _quoted_part(est, table):
	"""The panel or inverter the estimate is quoted with - not one of its options - as its make,
	size and count: "Rayzon · 550 Wp × 6", "Solinteg · 3.3 kW"."""
	rows = est.get(table) or []
	row = next((r for r in rows if not r.get("is_option")), rows[0] if rows else None)
	if not row:
		return ""
	if table == "panels":
		make, size, count = row.panel_make, flt(row.panel_capacity_wp), cint(row.panel_count or row.nos)
		size = "{0:g} Wp".format(size) if size else ""
	else:
		make, size, count = row.inverter_make, flt(row.inverter_capacity_kw), cint(row.inverter_count or row.nos)
		size = "{0:g} kW".format(size) if size else ""
	if size and count > 1:
		size += " × {0}".format(count)
	make = (frappe.db.get_value("Component Make", make, "make_name") or make) if make else ""
	# The size and count keep together when the cell wraps; the line breaks after the make.
	return " · ".join(p for p in (make, size.replace(" ", " ")) if p)


def estimate_rows(names):
	"""Each estimate as the Design Estimates table shows it, readable ones only, in order."""
	rows = []
	for name in dict.fromkeys(n for n in names or [] if n):
		if not frappe.db.exists("Solar Design Estimate", name) or not frappe.has_permission("Solar Design Estimate", "read", name):
			continue
		est = frappe.get_doc("Solar Design Estimate", name)
		total = flt(est.commercials()["total"])
		rows.append({
			"name": est.name,
			"date": format_date(est.estimate_date) if est.estimate_date else "",
			"package": link_title("Solar Package", est.solar_package) if est.solar_package else "",
			"panel": _quoted_part(est, "panels"),
			"inverter": _quoted_part(est, "inverters"),
			"capacity_kw": flt(est.final_capacity_kw),
			"total": total,
			"total_label": frappe.utils.fmt_money(total, currency="INR"),
			"route": "/a3solaportal/design-estimates/{0}/design".format(frappe.utils.quote(est.name)),
			"draft": est.docstatus == 0,
		})
	return rows


# ------------------------------------------------------------------ endpoints
@frappe.whitelist()
def lead_details(lead=None, solar_consumer=None, proposal=None):
	"""What choosing a lead (or then a consumer) fills in, the desk form's `proposal_defaults`
	with the estimates as the table shows them and the lead's proposal if it has one."""
	if not lead:
		return {"values": {}, "site": _site({}), "rows": [], "available": [], "existing": None}
	frappe.has_permission("Lead", "read", lead, throw=True)
	values = proposal_defaults_for(lead, solar_consumer)
	rows = estimate_rows(lead_estimates(lead, values.get("solar_consumer")))
	existing = frappe.db.get_value(DOCTYPE, {"lead": lead, "name": ["!=", proposal or ""], "docstatus": ["<", 2]}, "name")
	return {
		"values": {f: values.get(f) or "" for f in EDITABLE if f in values},
		"site": _site(values),
		"rows": rows,
		"available": rows,
		"existing": {"name": existing, "route": record_route(SLUG, existing)} if existing else None,
	}


@frappe.whitelist()
def save_proposal(values, estimates=None, name=None):
	"""Create the proposal, or save its details, and return its page.

	`values` holds only the fields this page asks for; `estimates` the design estimates in
	order, the first being the base. Everything else - the base estimate field, the row
	totals, the site details, the offer - is filled by the proposal's own `validate`.
	"""
	values = frappe.parse_json(values) or {}
	estimates = frappe.parse_json(estimates) if isinstance(estimates, str) else (estimates or [])
	if name:
		doc = _load_for_edit(name)
	else:
		frappe.has_permission(DOCTYPE, "create", throw=True)
		doc = frappe.new_doc(DOCTYPE)
		doc.company = frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")
	if not (values.get("lead") or "").strip():
		frappe.throw(_("Choose the lead this proposal is for."), frappe.MandatoryError)
	issued = doc.docstatus == 1
	for fieldname in EDITABLE:
		# An issued proposal belongs to its lead and consumer; the rest can change.
		if fieldname in values and not (issued and fieldname in ("lead", "solar_consumer")):
			doc.set(fieldname, (values.get(fieldname) or "").strip() or None)
	doc.set("design_estimates", [])
	for estimate in dict.fromkeys(e for e in estimates if e):
		doc.append("design_estimates", {"solar_design_estimate": estimate})
	if doc.design_estimates:
		doc.solar_design_estimate = doc.design_estimates[0].solar_design_estimate
	if issued:
		_revise(doc)
	elif name:
		doc.save()
	else:
		doc.insert()
	return {"name": doc.name, "route": record_route(SLUG, doc.name)}


@frappe.whitelist()
def estimate_boms(estimates=None):
	"""The proposal page's BOM tab: each design estimate's Material BOM, Structure BOM and
	Expenses, in the order given - Option 1 the base - read from the estimates as they are now.
	Nothing of it is saved with the proposal; the rows are changed on the estimate."""
	from a3_sola.solar_crm.doctype.solar_design_estimate.solar_design_estimate import bom_tables

	names = frappe.parse_json(estimates) if isinstance(estimates, str) else (estimates or [])
	blocks = []
	for number, name in enumerate(dict.fromkeys(n for n in names or [] if n), start=1):
		if not frappe.db.exists("Solar Design Estimate", name) or not frappe.has_permission("Solar Design Estimate", "read", name):
			continue
		est = frappe.get_doc("Solar Design Estimate", name)
		blocks.append({
			"number": number, "name": est.name,
			"package": link_title("Solar Package", est.solar_package) if est.solar_package else "",
			"route": "/a3solaportal/design-estimates/{0}/design".format(frappe.utils.quote(est.name)),
			"boms": bom_tables(est),
		})
	if not blocks:
		return ""
	return frappe.render_template("a3_sola/templates/includes/proposal_estimate_boms.html",
		{"blocks": blocks, "money": lambda v: frappe.utils.fmt_money(flt(v), currency="INR")})


@frappe.whitelist()
def pdf(name, download=0, customer_file=0):
	"""The proposal as its customer receives it - the Solar Proposal Document print - to read
	in the browser, or to save with `download=1`; with `customer_file=1` named for the
	customer ("Muzzammil Afridi Proposal.pdf", customer_file_name), as the list's WhatsApp
	button saves it to drop into the chat. Read with the caller's own permissions."""
	from frappe.utils.pdf import get_pdf

	from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import proposal_print_format

	doc = load_record(SLUG, name, "read")
	html = frappe.get_print(doc.doctype, doc.name, print_format=proposal_print_format(doc), no_letterhead=0)
	frappe.local.response.filename = customer_file_name(doc) if frappe.utils.cint(customer_file) \
		else "{0}.pdf".format(doc.get("proposal_file_name") or doc.name)
	frappe.local.response.filecontent = get_pdf(html)
	frappe.local.response.type = "download" if frappe.utils.cint(download) else "pdf"


def customer_file_name(doc):
	"""The proposal's PDF named for its customer: "Muzzammil Afridi Proposal.pdf"."""
	import re

	who = re.sub(r"[^\w .-]+", " ", doc.get("customer_name") or "").strip()
	return "{0} Proposal.pdf".format(" ".join(who.split()) or doc.name)


# ---------------------------------------------------- made from the design estimate
#: What the proposal's first page asks for on the builder's Proposal tab. Who it is for is
#: the estimate's, shown and not asked.
WHO = ("lead", "solar_consumer", "site_survey")
ASKED = ("proposal_date",) + CUSTOMER + LETTER


def design_route_of(proposal):
	"""Where a proposal is edited: step one (Proposal details) of the estimate it quotes - the
	one its base was saved from - from where its options and then its Proposal tab save it
	again. None when that estimate is gone."""
	from a3_sola.api import portal_estimate

	base = frappe.db.get_value(DOCTYPE, proposal, "solar_design_estimate")
	if not base or not frappe.db.exists("Solar Design Estimate", base):
		return None
	return portal_estimate.details_route(portal_estimate.root_of(frappe.get_doc("Solar Design Estimate", base)).name)


def _estimates_of(root):
	"""A root estimate and the estimates its options were saved as."""
	return [root.name] + [r.design_estimate for r in root.get("sizing_options") or [] if r.design_estimate and r.design_estimate != root.name]


def proposal_of(root):
	"""The proposal a root estimate's options are in - the one that quotes any of them, else the
	lead's one proposal - or None while there is none."""
	names = _estimates_of(root)
	found = frappe.db.get_value("Solar Proposal Estimate", {"solar_design_estimate": ["in", names], "parenttype": DOCTYPE,
		"docstatus": ["<", 2]}, "parent")
	if not found:
		found = frappe.db.get_value(DOCTYPE, {"solar_design_estimate": ["in", names], "docstatus": ["<", 2]}, "name")
	if not found and root.lead:
		found = frappe.db.get_value(DOCTYPE, {"lead": root.lead, "docstatus": ["<", 2]}, "name")
	return found


def option_estimates(root):
	"""The options of a root estimate as the proposal's estimates: the recommended first (the
	base), then the rest in tab order, each with the estimate it is saved as - "" while not."""
	from a3_sola.api import portal_estimate

	tabs = portal_estimate.option_tabs(root)
	return [{"key": t["key"], "number": t["number"], "recommended": t["recommended"], "estimate": t["estimate"] or "",
		"package": t["package"], "capacity": t["capacity"], "parts": t["parts"],
		"route": "/a3solaportal/design-estimates/{0}/design".format(frappe.utils.quote(t["estimate"])) if t["estimate"] else ""}
		for t in sorted(tabs, key=lambda t: (not t["recommended"], t["number"]))]


def proposal_state(root):
	"""What the builder's Proposal tab paints: the proposal the options are in, if any; the
	fields of its first page, valued from it, else from the estimate's lead and customer; the
	site details; and the options as its estimates, those not saved yet marked."""
	existing = proposal_of(root)
	doc = frappe.get_doc(DOCTYPE, existing) if existing and frappe.has_permission(DOCTYPE, "read", existing) else None
	lead = root.lead or (frappe.db.get_value("Solar Consumer", root.solar_consumer, "lead") if root.solar_consumer else None)
	defaults = proposal_defaults_for(lead, root.solar_consumer) if (lead or root.solar_consumer) else {}
	if doc:
		values = {f: doc.get(f) for f in EDITABLE}
	else:
		values = {f: defaults.get(f) for f in CUSTOMER}
		values.update({"lead": lead, "solar_consumer": root.solar_consumer or defaults.get("solar_consumer"),
			"site_survey": root.site_survey or defaults.get("site_survey"), "remarks": None})
	values["proposal_date"] = str(values.get("proposal_date") or today())
	sections = _sections(values)
	for section in sections:
		for field in section["fields"]:
			if field["fieldname"] in WHO:
				# The estimate's: shown, not asked.
				field["locked"] = True
				field["display"] = link_title(frappe.get_meta(DOCTYPE).get_field(field["fieldname"]).options, field["value"]) if field["value"] else ""
	sections[0]["note"] = _("Who it is for is the design estimate's. The rest is filled from the lead and its customer; change what the proposal should say.")
	options = option_estimates(root)
	current = doc.versions[-1] if doc and doc.versions else None
	return {
		"existing": {"name": doc.name, "route": record_route(SLUG, doc.name), "status": doc.status or "Draft",
			"issued": doc.docstatus == 1, "has_versions": bool(doc.versions), "current_version": current.version_no if current else 0,
			"next_version": (current.version_no if current else 0) + 1} if doc else None,
		"can_write": bool(doc.has_permission("write") and doc.docstatus < 2) if doc else bool(frappe.has_permission(DOCTYPE, "create")),
		"sections": sections,
		"site": _site(doc or defaults),
		"options": options,
		"unsaved": [o["number"] for o in options if not o["estimate"]],
	}


@frappe.whitelist(methods=["POST"])
def save_from_estimate(name, values):
	"""Make the proposal of a design estimate's options from its builder's Proposal tab, or save
	it again: every option, saved as an estimate, is one of its estimates, the recommended one
	the base. An issued proposal takes the change as a new version. Returns the proposal's page."""
	from a3_sola.api import portal_estimate

	root = portal_estimate.root_of(portal_estimate._load(name, "read"))
	options = option_estimates(root)
	unsaved = [str(o["number"]) for o in options if not o["estimate"]]
	if unsaved:
		frappe.throw(_("Save every option first: Option {0} is not saved as an estimate yet.").format(", ".join(unsaved)),
			title=_("Options Not Saved"))
	lead = root.lead or (frappe.db.get_value("Solar Consumer", root.solar_consumer, "lead") if root.solar_consumer else None)
	if not lead:
		frappe.throw(_("The estimate's customer has no lead, and a proposal belongs to a lead."), frappe.MandatoryError)
	posted = frappe.parse_json(values) or {}
	values = {f: posted.get(f) for f in ASKED if f in posted}
	values.update({"lead": lead, "solar_consumer": root.solar_consumer, "site_survey": root.site_survey})
	existing = proposal_of(root)
	estimates = [o["estimate"] for o in options]
	if existing:
		# Estimates the proposal quotes from elsewhere stay, after these; an option taken off
		# this design does not (dropped_options, in the proposal's validate).
		estimates += [r.solar_design_estimate for r in frappe.get_doc(DOCTYPE, existing).get("design_estimates") or []
			if r.solar_design_estimate and r.solar_design_estimate not in estimates]
	return save_proposal(values, estimates, existing)


def unproposed_estimates(limit=100):
	"""The design estimates not yet made into a proposal - the roots whose options are in none -
	newest first, for the Solar Design Proposal list: each opens on its builder."""
	from a3_sola.api import portal_estimate

	quoted = set(frappe.get_all("Solar Proposal Estimate", filters={"parenttype": DOCTYPE, "docstatus": ["<", 2]},
		pluck="solar_design_estimate"))
	quoted |= set(frappe.get_all(DOCTYPE, filters={"docstatus": ["<", 2]}, pluck="solar_design_estimate"))
	rows = frappe.get_list("Solar Design Estimate", filters={"docstatus": ["<", 2], "parent_estimate": ["is", "not set"]},
		fields=["name", "lead", "solar_consumer", "solar_package", "final_capacity_kw", "estimate_date", "modified", "docstatus"],
		order_by="modified desc", limit_page_length=max(limit * 2, 200))
	out = []
	for row in rows:
		options = [o for o in frappe.get_all("Design Estimate Sizing Option", filters={"parent": row.name, "parenttype": "Solar Design Estimate"},
			pluck="design_estimate") if o]
		if row.name in quoted or any(o in quoted for o in options):
			continue
		subject = row.solar_consumer or row.lead
		out.append({
			"name": row.name,
			"customer": link_title("Solar Consumer" if row.solar_consumer else "Lead", subject) if subject else row.name,
			"package": link_title("Solar Package", row.solar_package) if row.solar_package else "",
			"capacity": "{0:g} kW".format(flt(row.final_capacity_kw)) if flt(row.final_capacity_kw) else "",
			"date": format_date(row.estimate_date) if row.estimate_date else "",
			"changed": frappe.utils.format_datetime(row.modified, "d MMM, h:mm a") if row.modified else "",
			"options": len(options) or 1,
			"draft": cint(row.docstatus) == 0,
			"route": portal_estimate.design_route(row.name),
		})
		if len(out) >= limit:
			break
	return out


def list_columns(records):
	"""The Solar Design Proposal list's columns after the customer's name (collections.list_context):
	the proposal over its date; the consumer - the site's location, its district in a pill and the
	consumer number; the quotation made from the proposal over its date; and its status, a badge. The mobile number
	is the line under the name. The sequence is not shown: it is the proposal number's own last part.

	Returns (headers, {proposal: {"sub", "cells"}}). The quotation is its current version's, as the
	proposal's page shows it (version_quotations) - none while that version has none - read with the
	person's own permissions: one they may not open is not named."""
	from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import QUOTATION_FIELDS, version_quotations

	names = [r.name for r in records] or [""]
	proposals = frappe.get_all(DOCTYPE, filters={"name": ["in", names]},
		fields=["name", "mobile_no", "proposal_date", "location", "district", "consumer_number", "status"])
	quotations = {}
	if frappe.has_permission("Quotation", "read"):
		found, versions = {}, {}
		for q in frappe.get_list("Quotation", filters={"solar_proposal": ["in", names], "docstatus": ["<", 2]},
				fields=list(QUOTATION_FIELDS), order_by="creation desc"):
			found.setdefault(q.solar_proposal, []).append(q)
		for v in frappe.get_all("Solar Proposal Version", filters={"parenttype": DOCTYPE, "parent": ["in", list(found) or [""]]},
				fields=["parent", "version_no", "version_date", "solar_design_estimate", "outcome"], order_by="idx asc"):
			versions.setdefault(v.parent, []).append(v)
		for name, rows in found.items():
			history = versions.get(name) or []
			if not history:
				quotations[name] = rows[0]
				continue
			by_version = version_quotations(frappe._dict(name=name, versions=history), rows)
			if cint(history[-1].version_no) in by_version:
				quotations[name] = by_version[cint(history[-1].version_no)]

	def date(value):
		return format_date(value, "medium") if value else ""

	rows = {}
	for p in proposals:
		q = quotations.get(p.name) or frappe._dict()
		rows[p.name] = {"sub": p.mobile_no or "", "cells": [
			_lines({"text": p.name}, {"text": date(p.proposal_date)}),
			_lines({"text": p.location}, {"text": p.district, "pill": True}, {"text": p.consumer_number}),
			_lines({"text": q.name}, {"text": date(q.transaction_date)}),
			{"text": p.status or "—", "lines": [], "primary": False, "num": False,
				"status": True, "badge": bool(p.status), "route": None},
		]}
	headers = [{"label": _(label), "num": False, "status": False} for label in ("Design Proposal", "Consumer", "Quotation")]
	headers.append({"label": _("Status"), "num": False, "status": True})
	return headers, rows


def _lines(*lines):
	"""A list cell of lines stacked - {text, pill} - leaving out the empty ones; a dash with none."""
	lines = [line for line in lines if line.get("text")]
	return {"text": lines[0]["text"] if lines else "—", "lines": lines, "primary": False, "num": False,
		"status": False, "badge": False, "route": None}


# ------------------------------------------------------------------ Revise
# The record page's Revise popup asks which design estimate the next version quotes - one of
# the customer's, a radio each - and can add one there and then: a package, built with one
# of its options, saved as an estimate (`add_option`), which the new version then quotes.

def _revise_names(doc):
	"""The design estimates Revise lists: the customer's, oldest first, and any the proposal
	lists besides."""
	from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import lead_estimates

	return list(dict.fromkeys(lead_estimates(doc.lead, doc.solar_consumer)
		+ [r.solar_design_estimate for r in doc.get("design_estimates") or [] if r.solar_design_estimate]))


def _option_key(package, pricing_option, inverter_make):
	"""What makes two options one: the package and its Pricing Options row - or, for a
	package without them, its inverter."""
	return (package, pricing_option) if pricing_option else (package, "", inverter_make or "")


def existing_options(doc):
	"""{option key: design estimate} for the estimates Revise lists, each by the option it is
	built on (its recommended sizing row); the oldest where two are."""
	names = _revise_names(doc)
	order = {name: i for i, name in enumerate(names)}
	rows = frappe.get_all("Design Estimate Sizing Option", filters={"parenttype": "Solar Design Estimate",
		"parent": ["in", names or [""]], "is_recommended": 1},
		fields=["parent", "solar_package", "pricing_option", "inverter_make"])
	out = {}
	for row in sorted(rows, key=lambda r: order.get(r.parent, 0)):
		if row.solar_package:
			out.setdefault(_option_key(row.solar_package, row.pricing_option, row.inverter_make), row.parent)
	return out


def revise_estimates(doc):
	"""The design estimates the proposal's next version can quote, newest first: the
	customer's, and any the proposal already lists; each says which versions quoted it."""
	names = _revise_names(doc)
	quoted = {}
	for v in doc.get("versions") or []:
		quoted.setdefault(v.solar_design_estimate, []).append(v.version_no)
	return [dict(entry, versions=quoted.get(entry["value"], [])) for entry in estimate_entries(names)]


def estimate_entries(names):
	"""Design estimates as the popup lists them, newest first: the package, then the id, the
	size, the inverter and panel its recommended option is built with, and its total - what a
	quotation of it comes to, as the Design Comparison shows it (else that option's price)."""
	from a3_sola.solar_crm.doctype.solar_package.solar_package import combination

	names = [n for n in names or [] if n] or [""]
	rows = frappe.get_all("Solar Design Estimate", filters={"name": ["in", names], "docstatus": ["<", 2]},
		fields=["name", "solar_package", "final_capacity_kw"], order_by="creation desc")
	options = {o.parent: o for o in frappe.get_all("Design Estimate Sizing Option", filters={
		"parenttype": "Solar Design Estimate", "parent": ["in", names], "is_recommended": 1},
		fields=["parent", "solar_package", "pricing_option", "panel_make", "inverter_make", "package_cost"])}
	makes = dict(frappe.get_all("Component Make", fields=["name", "make_name"], as_list=True))
	packages = dict(frappe.get_all("Solar Package", fields=["name", "package_name"], as_list=True))
	out = []
	for row in rows:
		option = options.get(row.name) or frappe._dict()
		package = option.solar_package or row.solar_package
		combo = combination(package, option.pricing_option) if package and option.pricing_option else None
		inverter = makes.get(option.inverter_make) or option.inverter_make
		panel = makes.get(option.panel_make) or option.panel_make
		if combo and flt(combo.module.module_wattage):
			panel = "{0} {1:g} Wp".format(panel or makes.get(combo.module.module_make) or "", flt(combo.module.module_wattage)).strip()
		out.append({
			"value": row.name,
			"package": packages.get(package) or package or _("No package"),
			"detail": " · ".join(p for p in (
				row.name,
				"{0:g} kW".format(flt(row.final_capacity_kw)) if flt(row.final_capacity_kw) else "",
				_("{0} inverter").format(inverter) if inverter else "",
				_("{0} panels").format(panel) if panel else "") if p),
			"cost": flt(frappe.get_doc("Solar Design Estimate", row.name).commercials().get("total"))
				or flt(option.package_cost),
		})
	return out


def _design_of(doc):
	"""The design estimate a new option is added to: the one the proposal's base was saved
	from (its root), else the base itself; None when it has none."""
	from a3_sola.api import portal_estimate

	if not doc.solar_design_estimate or not frappe.db.exists("Solar Design Estimate", doc.solar_design_estimate):
		return None
	return portal_estimate.root_of(frappe.get_doc("Solar Design Estimate", doc.solar_design_estimate))


def revise_packages(doc, design=None):
	"""The packages a new option can be built on, each with its options: those that fit the
	design - its connection, its system type, and a DCR package with subsidy, any other
	without - as the design page lists them for it. An option is one of the package's Pricing
	Options (its inverter with the panel it is priced on), else one of its inverters.

	An option a design estimate is built on already - one Revise lists - says which
	(`exists`): it is chosen there, not made again (add_option)."""
	from a3_sola.solar_crm.doctype.solar_package.solar_package import package_components, package_phases

	design = design or _design_of(doc)
	if not design:
		return []
	taken = existing_options(doc)
	phase, system, subsidy = design.connection_type, design.system_type, design.subsidy_option
	choices = link_choices("Solar Package")
	info = {r.name: r for r in frappe.get_all("Solar Package", filters={"name": ["in", [c["value"] for c in choices] or [""]]},
		fields=["name", "package_name", "system_type", "is_dcr_compliant", "capacity_kw"])}
	out = []
	for choice in choices:
		pkg = info.get(choice["value"])
		if not pkg:
			continue
		phases = package_phases(pkg.name)
		if (phase and phases and phase not in phases) or (system and pkg.system_type and pkg.system_type != system) \
				or (subsidy == "With Subsidy" and not pkg.is_dcr_compliant) \
				or (subsidy == "Without Subsidy" and pkg.is_dcr_compliant):
			continue
		parts = package_components(pkg.name, phase)
		options = [{"pricing_option": p["value"], "inverter_make": p["inverter"], "inverter": p["inverter_label"],
			"panel": p["panel_label"], "cost": flt(p["cost"]), "default": bool(p["default"])}
			for p in parts["pricing"] if not phase or p["phase"] in ("", phase)]
		if not options:
			options = [{"pricing_option": "", "inverter_make": i["value"], "inverter": i["label"],
				"panel": i.get("panel_label") or "", "cost": flt(i["cost"]), "default": bool(i["default"])}
				for i in parts["inverters"]]
		for option in options:
			option["exists"] = taken.get(_option_key(pkg.name, option["pricing_option"], option["inverter_make"])) or ""
		if options:
			out.append({"value": pkg.name, "label": pkg.package_name or pkg.name,
				"capacity": "{0:g} kW".format(flt(pkg.capacity_kw)) if flt(pkg.capacity_kw) else "", "options": options})
	return out


@frappe.whitelist(methods=["POST"])
def add_option(solar_proposal, solar_package, pricing_option=None, inverter_make=None):
	"""Save a new design estimate for the proposal's next version, from the Revise popup:
	`solar_package` built with one of its options (revise_packages) - a Pricing Options row,
	else an inverter - for the same customer, connection and subsidy.

	It is an option of the design the proposal quotes, added to it and saved from it as the
	design page saves one - so it is a tab of its own there - unless that design is submitted:
	then it is an estimate beside it. Returns it as the popup lists it (estimate_entries).
	"""
	from a3_sola.api import portal_estimate
	from a3_sola.solar_crm.doctype.solar_design_estimate.solar_design_estimate import SIZING_FIELDS

	doc = frappe.get_doc(DOCTYPE, solar_proposal)
	doc.check_permission("write")
	if cint(doc.docstatus) == 2:
		frappe.throw(_("A cancelled proposal cannot be revised."))
	frappe.has_permission("Solar Design Estimate", "create", throw=True)
	design = _design_of(doc)
	if not design:
		frappe.throw(_("This proposal quotes no design estimate to add an option to."))
	package = next((p for p in revise_packages(doc, design) if p["value"] == solar_package), None)
	if not package:
		frappe.throw(_("{0} is not offered for this design: its connection, system type or subsidy is another.").format(
			link_title("Solar Package", solar_package) if solar_package else _("That package")))
	option = next((o for o in package["options"] if (o["pricing_option"] == pricing_option if pricing_option
		else not o["pricing_option"] and o["inverter_make"] == inverter_make)), None)
	if not option:
		frappe.throw(_("That option is no longer one of {0}'s. Reload the page and choose again.").format(package["label"]))
	if option["exists"]:
		# One design estimate for each of a package's pricing options.
		frappe.throw(_("{0} with {1} already has design estimate {2}. Choose it in the list instead of making another.")
			.format(package["label"], option["inverter"], option["exists"]), title=_("Already Made"))

	values = {field: design.get(field) for field in SIZING_FIELDS}
	# The package's own size: the capacity of the design's option was typed for its package.
	values.update({"solar_package": package["value"], "override_capacity_kw": None, "is_recommended": 0,
		"pricing_option": option["pricing_option"] or None, "inverter_make": option["inverter_make"]})
	if cint(design.docstatus) == 0 and design.has_permission("write"):
		row = design.append("sizing_options", values)
		design.save()
		estimate = portal_estimate.save_option(design, row.name)
	else:
		estimate = portal_estimate.save_new_estimate(design, values)
	return dict(estimate_entries([estimate.name])[0], versions=[])


def _revise(doc):
	"""Save an issued proposal's changes as a revision of it.

	A submitted document skips `validate`, so the steps it would run are run here: the
	site details from the lead, the estimates' rows and totals, the offer. Once a version
	has gone out, the change opens the next one (R2, R3 ...), as Revise does on the record
	page; the version that was sent stays as it was.
	"""
	from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import _open_version, _save_version_change

	doc.fill_from_lead()
	doc.fill_design_estimates()
	doc.pull_from_estimate()
	doc.compose_file_name()
	if doc.versions:
		_open_version(doc, notes=_("Edited on the portal"))
	_save_version_change(doc)
