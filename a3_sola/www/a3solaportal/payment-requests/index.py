# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Dealer Payment Requests: Accounts approves a dealer's request and pays it (api/dealers)."""

import frappe

from a3_sola.api import dealers
from a3_sola.api.dealer_tasks import session_company
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1
ROUTE = "/a3solaportal/payment-requests"


def get_context(context):
	require_login(ROUTE)
	if not dealers.can_release():
		raise frappe.PermissionError
	fill_shell(context, active_route=ROUTE, page_title="Dealer Payment Requests",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Dealer Payment Requests"}])
	context.requests = dealers.payment_requests()
	context.company = session_company()
	return context
