# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Share messages page: a company's admin words the WhatsApp and email texts its documents
go out with (api/share_messages). Admins only."""

import frappe

from a3_sola.api import portal_users, share_messages
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(share_messages.ROUTE)
	portal_users.require_admin()
	fill_shell(
		context,
		active_route=share_messages.ROUTE,
		page_title="Share Messages",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Share Messages"}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.texts = share_messages.page(portal_users._company())
	return context
