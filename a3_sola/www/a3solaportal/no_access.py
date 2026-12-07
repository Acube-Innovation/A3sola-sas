# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Drawn in place of a portal page the signed-in user may not open (api/desk_access.PortalPage)."""

import frappe

from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/dashboard")
	path = frappe.local.request.path if getattr(frappe.local, "request", None) else ""
	fill_shell(context, active_route=path, page_title="Not available",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Not available"}])
	reason = (frappe.flags.get("a3s_denied_reason") or "").strip()
	context.denied_reason = reason if reason and len(reason) < 200 else ""
	return context
