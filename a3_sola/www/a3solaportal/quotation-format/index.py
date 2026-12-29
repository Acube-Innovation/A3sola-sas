# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Quotation Format page: a company's admin words and lays out its quotation and previews it
(api/quotation_format). Admins only."""

import frappe

from a3_sola.api import portal_users, quotation_format
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(quotation_format.ROUTE)
	portal_users.require_admin()
	fill_shell(
		context,
		active_route=quotation_format.ROUTE,
		page_title="Quotation Format",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Quotation Format"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.format = quotation_format.page(portal_users._company())
	return context
