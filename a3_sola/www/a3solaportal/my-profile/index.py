# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""My Profile: a dealer's own business, bank and logo details (api/dealer_portal.save_profile)."""

import frappe

from a3_sola.api import dealer_portal, dealers, partner_scope
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	require_login(dealer_portal.PROFILE_ROUTE)
	user = frappe.session.user
	# Everyone lands here after setting a password; only a dealer has a profile to fill in.
	if "dealer" not in partner_scope.partner_kinds(user) or not dealers.partner_for(user):
		frappe.local.flags.redirect_location = "/a3solaportal/dashboard"
		raise frappe.Redirect(302)
	fill_shell(
		context,
		active_route=dealer_portal.PROFILE_ROUTE,
		page_title="My Profile",
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": "My Profile"}],
	)
	context.saved = dealers.details(user)
	context.missing = dealers.missing(context.saved)
	context.sections = (
		("Business", (("company_name", "Business name", "Shop or firm, if you have one"), ("phone", "Phone", ""),
			("address_line1", "Address", ""), ("city", "City", ""), ("state", "State", ""), ("pincode", "PIN code", ""))),
		("Tax", (("pan", "PAN", ""), ("gstin", "GSTIN", "If registered"))),
		("Bank account for your payments", (("bank_name", "Bank", ""), ("account_holder", "Account holder", ""),
			("account_no", "Account number", ""), ("ifsc", "IFSC", ""))),
	)
	return context
