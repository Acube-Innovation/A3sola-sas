# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Roof Types: the company's roof types - their mounting and installation rates
per kW and their structure BOMs by panel capacity (api/roof_types). Admins only."""

import frappe

from a3_sola.api import roof_types
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1
ROUTE = "/a3solaportal/roof-types"


def get_context(context):
	require_login(ROUTE)
	data = roof_types.data()  # refuses anyone but an admin
	fill_shell(
		context,
		active_route=ROUTE,
		page_title="Roof Types",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Roof Types"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.data = data
	return context
