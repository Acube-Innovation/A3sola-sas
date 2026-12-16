# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Dealer Management page: an admin ticks the project tasks a dealer may work on his own
projects (api/dealer_tasks). Admins only."""

import frappe

from a3_sola.api import dealer_tasks, portal_users
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(dealer_tasks.ROUTE)
	portal_users.require_admin()
	fill_shell(
		context,
		active_route=dealer_tasks.ROUTE,
		page_title="Dealer Management",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Dealer Management"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.update(dealer_tasks.page_data(frappe.form_dict.get("dealer")))
	return context
