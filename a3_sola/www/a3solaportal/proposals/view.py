# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Detail page for one proposal, with its version history.

A proposal is the one document on the chain that goes out, comes back and goes out again,
so its page is the generic record view plus the history of that: what each version quoted,
how it was sent, and what the customer said. The actions that write that history are the
same whitelisted endpoints the desk calls.
"""

import frappe
from frappe.utils import cint, format_date

from a3_sola.www.a3solaportal import require_login
from a3_sola.www.a3solaportal.collections import detail_context, record_route

no_cache = 1

#: Tone for each outcome, so the history reads at a glance.
OUTCOME_TONE = {
	"Accepted": "green",
	"Revision Requested": "amber",
	"Rejected": "red",
	"Lost": "red",
	"Awaiting Response": "muted",
}

#: Tone for each status of the quotation a version was booked by.
QUOTATION_TONE = {
	"Ordered": "green",
	"Partially Ordered": "green",
	"Open": "blue",
	"Replied": "blue",
	"Draft": "amber",
	"Lost": "red",
	"Cancelled": "red",
	"Expired": "muted",
}


def get_context(context):
	name = (frappe.form_dict.get("name") or "").strip()
	require_login(record_route("proposals", name) if name else "/a3solaportal/proposals")
	detail_context(context, "proposals", name)

	doc = context.record
	# A proposal goes on after it is submitted: edited into a new version, regenerated,
	# dispatched. Only a cancelled one - replaced by its amendment - is closed.
	context.can_write = bool(doc.has_permission("write")) and frappe.utils.cint(doc.docstatus) < 2
	# Edited where it was made: step one of the estimate it quotes, then its System & commercials
	# tabs, then its Proposal tab, which saves it again (as a new version once issued).
	from a3_sola.api.portal_proposal import design_route_of

	context.edit_route = design_route_of(doc.name) or context.edit_route
	# Each version the client takes is quoted on its own (create_quotation): each version shows
	# its quotation, and Next steps the current version's - or Create quotation while it has none.
	from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import (
		version_choices, version_is_out, version_quotations,
	)

	quoted = version_quotations(doc)
	shown = quoted if frappe.has_permission("Quotation", "read") else {}
	# Newest first: the question on this page is what happened last. Each version says what it
	# quoted, whether the client took it, and the quotation that booked it.
	context.versions = [
		{
			"version_no": v.version_no,
			"package": _package_name(v.solar_design_estimate) or v.capacity_label or "",
			"outcome": v.outcome or "Awaiting Response",
			"tone": OUTCOME_TONE.get(v.outcome or "Awaiting Response", "muted"),
			"is_current": v.version_no == doc.current_version,
			"quotation": _quotation(shown.get(cint(v.version_no))),
		}
		for v in reversed(doc.versions or [])
	]
	context.has_versions = bool(context.versions)
	# The current version went to the client: Next steps offers Revise, not Regenerate.
	current = doc.versions[-1] if doc.versions else None
	context.version_out = version_is_out(current)
	context.current_version_no = current.version_no if current else 0
	# Create quotation asks which option the client chose; Revise, which estimate the new
	# version quotes - or a new one, from a package's options. Handed to portal_proposal.js as JSON.
	from a3_sola.api.portal_proposal import estimate_entries, revise_estimates, revise_packages
	from a3_sola.api.proposal_comparison import version_options

	# The proposal's options, by version (as the Design Comparison has them): the client may take
	# any of them, of this version or an earlier one. Listed newest version first.
	options, option_versions = version_options(doc)
	entries = {e["value"]: e for e in estimate_entries(options)}
	newest_first = sorted(options, key=lambda n: -(option_versions.get(n) or cint(context.current_version_no) + 1))
	context.proposal_choices = {
		"versions": version_choices(doc, quoted),
		"quote_estimates": [dict(entries[n], versions=[option_versions[n]] if n in option_versions else [])
			for n in newest_first if n in entries],
		"estimates": revise_estimates(doc),
		"next_version": context.current_version_no + 1,
		"packages": revise_packages(doc) if context.can_write and frappe.has_permission("Solar Design Estimate", "create") else [],
	}
	context.is_accepted = doc.status == "Accepted"
	# The current version's quotation; before there is a version, the proposal's.
	if current:
		context.quotation = quoted[cint(current.version_no)].name if cint(current.version_no) in quoted else None
	else:
		context.quotation = frappe.db.get_value("Quotation", {"solar_proposal": doc.name, "docstatus": ["<", 2]}, "name")
	# The chain's plain Create quotation would skip asking which version the client chose:
	# Next steps offers its own (portal_proposal_next.html) while the current version has no
	# quotation - an earlier version's is not shown there - and then the chain's card for it.
	context.chain_steps = [_quotation_step(doc, step, context.quotation) if step.get("key") == "quotation" else step
		for step in context.chain_steps or [] if step.get("key") != "quotation" or context.quotation]
	context.can_quote = bool(not context.quotation and context.versions
		and frappe.has_permission("Quotation", "create"))
	# Revise once a quotation has been raised from the proposal, of any version: before that
	# there is nothing quoted to revise.
	context.can_revise = bool(frappe.db.exists("Quotation", {"solar_proposal": doc.name, "docstatus": ["<", 2]}))
	# The version history, then the Design Comparison of the proposal's estimates: by version,
	# against Version 1's estimate, each option saying which version it is in.
	context.extra_template = "templates/includes/portal_proposal_extra.html"
	from a3_sola.api.proposal_comparison import render as render_comparison

	context.comparison_html = render_comparison(options, versions=option_versions)
	# Generate / Regenerate sits in Next steps, above Create quotation.
	context.chain_lead_template = "templates/includes/portal_proposal_next.html"
	# Once the proposal is saved it has a PDF, a draft as well (the print renders from the
	# record, not a version): view and download it (and Word, for the Administrator), send it
	# on WhatsApp or by email, or through the share sheet, beside Edit.
	from urllib.parse import quote

	from a3_sola.api import proposal_word
	from a3_sola.api.portal_share import share_links

	context.head_actions_template = "templates/includes/portal_share.html"
	context.share = share_links(doc, "/api/method/a3_sola.api.portal_proposal.pdf?name=" + quote(doc.name))
	if proposal_word.can_download():
		context.share["word"] = proposal_word.route(doc.name)
	# The actions below are unsafe methods on an authenticated session, so they need a token.
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _package_name(estimate):
	"""The name of the package a version quotes: its estimate's recommended option's, else the
	estimate's own - the package the proposal reads its capacity label from (pull_from_estimate)."""
	if not estimate or not frappe.db.exists("Solar Design Estimate", estimate):
		return ""
	est = frappe.get_cached_doc("Solar Design Estimate", estimate)
	row = next((o for o in est.options if o.is_recommended), None)
	package = (row.solar_package if row else None) or est.solar_package
	return (frappe.db.get_value("Solar Package", package, "package_name") or "") if package else ""


def _quotation(q):
	"""A version's quotation as its row in the history shows it, or None."""
	if not q:
		return None
	return {
		"name": q.name,
		"date": format_date(q.transaction_date, "medium") if q.transaction_date else "",
		"status": q.status or "",
		"tone": QUOTATION_TONE.get(q.status, "muted"),
	}


def _quotation_step(doc, step, quotation):
	"""The chain's quotation step as the card of `quotation` - the current version's, which
	the chain (the newest quotation of the proposal) need not have found."""
	if (step.get("card") or {}).get("name") == quotation:
		return step
	from a3_sola.api import portal_chain

	return dict(step, done=True, card=portal_chain._card(portal_chain.find_step(doc.doctype, step["slug"]), quotation))
