# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Items: the panels, inverters, meters and every other Item, with their papers (api/portal_catalog). Admins only."""

import frappe

from a3_sola.api import portal_catalog
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/items")
	require_admin()
	fill_shell(
		context,
		active_route="/a3solaportal/items",
		page_title="Items",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Items"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.data = portal_catalog.items()
	from a3_sola.api import catalogue

	# A company with its own catalogue may add more of the ready-made items, bundles and BOMs.
	context.own_catalogue = catalogue.owns_catalogue(catalogue.user_company())
	return context
