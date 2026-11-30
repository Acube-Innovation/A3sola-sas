# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > BOMs: what an Item is built from (api/portal_catalog). Admins only."""

import frappe

from a3_sola.api import portal_catalog
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/boms")
	require_admin()
	fill_shell(
		context,
		active_route="/a3solaportal/boms",
		page_title="BOMs",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "BOMs"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.data = portal_catalog.boms()
	return context
