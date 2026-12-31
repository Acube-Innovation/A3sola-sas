# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Company Details page (api/company_details). Admins only."""

import frappe

from a3_sola.api import company_details, portal_users
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(company_details.ROUTE)
	portal_users.require_admin()
	fill_shell(
		context,
		active_route=company_details.ROUTE,
		page_title="Company Details",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Company Details"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.company = company_details.page(portal_users._company())
	return context
