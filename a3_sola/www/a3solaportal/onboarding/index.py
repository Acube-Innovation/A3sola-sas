# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Onboarding: where a new company's admin lands after first sign-in (dashboard._setup_first), to
set up the product catalogue (api/catalogue). A focused page: no menu, nothing else to wander
into. Once setup is done, set up or skipped, this page sends you to the dashboard; more ready-made
items can be added any time from Items -> Add ready-made (www/a3solaportal/catalogue-setup)."""

import frappe

from a3_sola.api import catalogue
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1

def get_context(context):
	require_login("/a3solaportal/onboarding")
	require_admin()
	company = catalogue.user_company()
	running = (frappe.cache.get_value(catalogue.PROGRESS_KEY.format(company)) or {}).get("state") == "running"
	if not catalogue.owns_catalogue(company) or not (catalogue.setup_pending(company) or running):
		frappe.local.flags.redirect_location = "/a3solaportal/dashboard"
		raise frappe.Redirect
	fill_shell(context, active_route="/a3solaportal/onboarding", page_title="Welcome to A3 Sola", crumbs=[])
	context.focus_mode = True
	catalogue.page_context(context, company)
	return context
