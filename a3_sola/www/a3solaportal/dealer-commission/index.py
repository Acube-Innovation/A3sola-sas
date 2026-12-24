# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""My Commission: a dealer's own sales and where each commission stands (api/dealer_portal)."""

import frappe

from a3_sola.api import dealer_portal, dealer_statement
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(dealer_portal.ROUTE)
	dealer_portal.require_dealer()
	fill_shell(
		context,
		active_route=dealer_portal.ROUTE,
		page_title="My Commission",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "My Commission"}],
	)
	context.summary = dealer_portal.summary()
	context.sales = dealer_portal.rows()
	context.months = dealer_statement.months()
	context.bills = dealer_portal.bills()
	return context
