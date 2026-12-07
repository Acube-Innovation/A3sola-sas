# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Set up your product catalogue: a new company's first screen (api/catalogue). The admin chooses
which of the global items, bundles, BOMs and packages to start with; each is copied into the
company's own catalogue, packages as drafts, nothing priced. Asked on first sign-in, and open
again from Items to add more."""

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
	context.first_name = (frappe.db.get_value("User", frappe.session.user, "first_name") or "").strip()
	context.company = company
	offer = catalogue.preview()
	sizes = offer["package_sizes"]
	context.choices = [
		{"key": "items", "icon": "ic-box", "unit": "items", "title": "Ready-made items",
			"text": "Panels, inverters, meters and other parts, with their datasheets, so you don't have to type them in.",
			"count": offer["items"], "chips": ["{0} {1}".format(k["count"], k["label"]) for k in offer["item_kinds"]]},
		{"key": "bundles", "icon": "ic-stack", "unit": "bundles", "title": "Bundles",
			"text": "Sets of items sold together as one, such as an inverter with its accessories. Their items come with them.",
			"count": offer["bundles"], "chips": offer["bundle_names"]},
		{"key": "boms", "icon": "ic-clipboard", "unit": "BOMs", "title": "Bills of materials",
			"text": "The parts that go into a structure or an assembly, with their quantities. Their items come with them.",
			"count": offer["boms"], "chips": [n for n in offer["bom_names"] if n]},
		{"key": "packages", "icon": "ic-package", "unit": "packages", "title": "Solar packages",
			"text": "Complete systems ready to quote. They arrive as drafts: add your prices, then make each one Active.",
			"count": offer["packages"], "chips": ["{0:g} kW".format(k) for k in sizes[:6]] + (["+{0} more".format(len(sizes) - 6)] if len(sizes) > 6 else [])},
	]
	context.nothing_on_offer = not any(c["count"] for c in context.choices)
	return context
