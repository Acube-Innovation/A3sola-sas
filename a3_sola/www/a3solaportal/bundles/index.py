# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Bundles: one Item sold as a set of others (api/portal_catalog). Admins only."""

import frappe

from a3_sola.api import portal_catalog
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/bundles")
	require_admin()
	fill_shell(
		context,
		active_route="/a3solaportal/bundles",
		page_title="Bundles",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Bundles"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.data = portal_catalog.bundles()
	return context
