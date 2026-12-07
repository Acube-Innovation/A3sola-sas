# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Set up your product catalogue: a new company's first questions (api/catalogue). Ready-made
items, bundles, BOMs and packages, each copied in on request; packages arrive as drafts with no
prices. Asked of the company's admin on first sign-in, and open again from Items to add more."""

import frappe

from a3_sola.api import catalogue
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/catalogue-setup")
	require_admin()
	company = catalogue.user_company()
	if not catalogue.owns_catalogue(company):
		frappe.local.flags.redirect_location = "/a3solaportal/items"
		raise frappe.Redirect
	fill_shell(
		context,
		active_route="/a3solaportal/items",
		page_title="Set up your product catalogue",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Product catalogue"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.pending = catalogue.setup_pending(company)
	context.running = (frappe.cache.get_value(catalogue.PROGRESS_KEY.format(company)) or {}).get("state") == "running"
	offer = catalogue.offer()
	context.questions = [
		{"key": "items", "title": "Start with our ready-made items?",
			"text": "{0} panels, inverters, meters and other parts, with their datasheets, so you don't have to "
				"type them in. You put in your own prices.".format(offer["items"]),
			"count": offer["items"]},
		{"key": "bundles", "title": "Add the ready-made bundles?",
			"text": "{0} sets of items sold together as one, such as an inverter with its accessories. "
				"Their items are copied too.".format(offer["bundles"]),
			"count": offer["bundles"]},
		{"key": "boms", "title": "Add the ready-made BOMs?",
			"text": "{0} bills of materials: the parts that go into a structure or an assembly, with their "
				"quantities. Their items are copied too.".format(offer["boms"]),
			"count": offer["boms"]},
		{"key": "packages", "title": "Add the ready-made solar packages?",
			"text": "{0} packages{1}. They arrive as drafts with no prices: put in your prices, then make each "
				"one Active to quote it.".format(offer["packages"], " from {0:g} kW to {1:g} kW".format(*offer["kw"])
				if len(offer["kw"]) == 2 and offer["kw"][0] != offer["kw"][1] else ""),
			"count": offer["packages"]},
	]
	return context
