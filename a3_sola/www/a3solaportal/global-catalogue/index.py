# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Global Catalogue: every global Item, bundle, BOM and package, and whether
the company has its own copy yet (api/global_catalogue). The admin imports all of a kind, or
the ones they tick, into the company's catalogue. Admins only. A company on the shared
catalogue (no catalogue of its own) already sees every global record, so it is told so."""

import frappe

from a3_sola.api import catalogue, global_catalogue
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1
ROUTE = "/a3solaportal/global-catalogue"


def get_context(context):
	require_login(ROUTE)
	require_admin()
	fill_shell(
		context,
		active_route=ROUTE,
		page_title="Global Catalogue",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Global Catalogue"}],
	)
	company = catalogue.user_company()
	context.shared = not catalogue.owns_catalogue(company)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.tabs = [("items", "Items", "box"), ("bundles", "Bundles", "stack"), ("boms", "BOMs", "ledger"),
		("packages", "Packages", "package")]
	if not context.shared:
		context.data = {"lists": global_catalogue.listing(company),
			"progress": frappe.cache.get_value(global_catalogue.PROGRESS_KEY.format(company)) or {"state": "none"}}
	return context
