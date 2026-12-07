# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Set up your product catalogue: a new company's first screen (api/catalogue). The admin chooses
which of the global items, bundles, BOMs and packages to start with; each is copied into the
company's own catalogue, packages as drafts, nothing priced. First asked on the
Onboarding page (www/a3solaportal/onboarding) after sign-in; this page, under Items -> Add
ready-made, is for adding more later or after a skip."""

import frappe

from a3_sola.api import catalogue
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login("/a3solaportal/catalogue-setup")
	require_admin()
	company = catalogue.user_company()
	if not catalogue.owns_catalogue(company):
		frappe.local.flags.redirect_location = "/a3solaportal/items"
		raise frappe.Redirect
	fill_shell(
		context,
		active_route="/a3solaportal/items",
		page_title="Set up your product catalogue",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "Product catalogue"}],
	)
	catalogue.page_context(context, company)
	return context
