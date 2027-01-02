# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Shared chrome for the signed-in portal.

Every portal page renders the same shell - top bar, left navigation, user footer - and
differs only in its main content. That shell lives in `templates/portal_shell.html`;
this module gives each page's `get_context` one call that fills it, so the navigation and
the identity are defined once rather than copied into each page and drifting apart.
"""

import frappe

# The left-hand navigation, single-sourced here. Two groups mapping onto the app's own
# modules. Routes that have a bespoke portal view point at it; the rest fall back to the
# ERPNext desk list, which exists today, so every link resolves rather than 404ing.
#
# Each group carries a `key`: a stable id the shell uses for the heading's `aria-controls`
# and for remembering, per browser, whether the group is open. It is spelled out rather
# than derived from the label so that renaming a head never silently resets the state.
NAV_GROUPS = [
	{
		"key": "customer-relations",
		"label": "Customer Relations",
		# In the order the work happens: each item is the step after the one above it, and
		# the chain in `a3_sola.api.portal_chain` creates them in exactly this sequence.
		"items": [
			{"title": "Lead", "sub": "Prospects and enquiries", "ic": "lead", "route": "/a3solaportal/leads"},
			# Exhibitions and campaigns: each a QR code that turns visitors into leads (api/events).
			{"title": "Events", "sub": "QR registration and leads", "ic": "calendar", "route": "/a3solaportal/events"},
			{"title": "Customer", "sub": "Homes and businesses", "ic": "user", "route": "/a3solaportal/consumers"},
			# A dealer's own sales and commission (api/dealer_portal); dealers only (DEALER_NAV).
			{"title": "My Commission", "sub": "Sales, earned and paid", "ic": "wallet", "route": "/a3solaportal/dealer-commission"},
			{"title": "My Profile", "sub": "Business, bank and logo", "ic": "user", "route": "/a3solaportal/my-profile"},
			{"title": "Site Survey", "sub": "Roof and load", "ic": "pin", "route": "/a3solaportal/site-surveys"},
			{"title": "Subsidy Eligibility Check", "sub": "PM Surya Ghar", "ic": "check", "route": "/a3solaportal/subsidy-eligibility"},
			# One page for the design and the offer: its list is the proposals, each opened from
			# its first design estimate (details, then the system and commercials of each option,
			# then the proposal itself). The estimate list stays reachable by its link only.
			{"title": "Solar Design Proposal", "sub": "Design and offer", "ic": "doc", "route": "/a3solaportal/proposals"},
			{"title": "Quotation", "sub": "Priced offer", "ic": "calc", "route": "/a3solaportal/quotations"},
			{"title": "Sales Order", "sub": "Confirmed orders", "ic": "cart", "route": "/a3solaportal/sales-orders"},
			# Additional Structure, Additional Cable and Special Discount are entered in the design
			# estimate's System & commercials step, so they have no menu entry of their own.
		],
	},
	{
		"key": "operations-management",
		"label": "Operations Management",
		# The thirty tasks of a job, grouped as the work happens: paperwork, then
		# materials, then the site, then commissioning, then closing. Each item is the
		# document a task is executed in.
		"items": [
			{"title": "Task", "sub": "The thirty tasks", "ic": "checklist", "route": "/a3solaportal/installation-tasks"},
			{"title": "Statutory Fee Payment", "sub": "Form 1, Form 2, meter", "ic": "cash", "route": "/a3solaportal/fee-payments"},
			{"title": "Portal Application", "sub": "PM Surya Ghar, CEIG", "ic": "globe", "route": "/a3solaportal/portal-applications"},
			{"title": "Loan Application", "sub": "Financed projects", "ic": "bank", "route": "/a3solaportal/loan-applications"},
			{"title": "Solar Agreement", "sub": "Stamp paper and terms", "ic": "scroll", "route": "/a3solaportal/agreements"},
			{"title": "Installation Work Order", "sub": "Structure and install", "ic": "clipboard", "route": "/a3solaportal/work-orders"},
			{"title": "Purchase Order", "sub": "Material procurement", "ic": "box", "route": "/a3solaportal/purchase-orders"},
			{"title": "Delivery Note", "sub": "Material dispatch", "ic": "truck", "route": "/a3solaportal/delivery-notes"},
			{"title": "Material Dispatch Notice", "sub": "Serials to contractor", "ic": "package", "route": "/a3solaportal/dispatch-notices"},
			{"title": "Document Pack", "sub": "Form 2, Form 3, handover", "ic": "stack", "route": "/a3solaportal/document-packs"},
			{"title": "Commissioning Report", "sub": "Handover reports", "ic": "bolt", "route": "/a3solaportal/commissioning"},
			{"title": "Installation Snag", "sub": "Defects and rectification", "ic": "alert", "route": "/a3solaportal/installation-snags"},
			{"title": "Customer Review", "sub": "Feedback and Google", "ic": "star", "route": "/a3solaportal/customer-reviews"},
			{"title": "Subsidy Claim", "sub": "Request to disbursement", "ic": "wallet", "route": "/a3solaportal/subsidy-claims"},
			{"title": "Reimbursement", "sub": "Claims, approval, payment", "ic": "wallet", "route": "/a3solaportal/reimbursements"},
		],
	},
	{
		"key": "project-management",
		"label": "Project Management",
		# What happens after commissioning: the project opens, it is billed, and it is
		# serviced for the life of the guarantee.
		"items": [
			{"title": "Project", "sub": "Delivery and service", "ic": "briefcase", "route": "/a3solaportal/projects"},
			{"title": "Solar Billing Plan", "sub": "Milestones to invoice", "ic": "calendar", "route": "/a3solaportal/billing-plans"},
			{"title": "Sales Invoice", "sub": "Raised against milestones", "ic": "receipt", "route": "/a3solaportal/sales-invoices"},
			{"title": "Purchase Invoice", "sub": "Supplier bills", "ic": "receipt", "route": "/a3solaportal/purchase-invoices"},
			{"title": "Payment Entry", "sub": "Money received", "ic": "wallet", "route": "/a3solaportal/payment-entries"},
			{"title": "Solar OM Contract", "sub": "Service cover", "ic": "scroll", "route": "/a3solaportal/om-contracts"},
			{"title": "Solar OM Visit", "sub": "Scheduled maintenance", "ic": "pin", "route": "/a3solaportal/om-visits"},
			{"title": "Service Ticket", "sub": "Faults and requests", "ic": "ticket", "route": "/a3solaportal/service-tickets"},
			{"title": "Solar Warranty Claim", "sub": "Against the supplier", "ic": "shield", "route": "/a3solaportal/warranty-claims"},
			{"title": "Generation Reading", "sub": "Output vs guarantee", "ic": "gauge", "route": "/a3solaportal/generation-readings"},
			{"title": "Statutory Fee Recovery", "sub": "Fees fronted, recovered", "ic": "refund", "route": "/a3solaportal/fee-recoveries"},
		],
	},
	{
		"key": "stores-accounts",
		"label": "Stores & Accounts",
		# Standard ERPNext documents, listed here because the operations team lives in
		# them daily and the app extends each one with the job it belongs to.
		"items": [
			{"title": "Material Request", "sub": "Procurement raised", "ic": "request", "route": "/a3solaportal/material-requests"},
			{"title": "Dealer Payment Requests", "sub": "Approve and pay dealers", "ic": "wallet", "route": "/a3solaportal/payment-requests"},
			{"title": "Purchase Receipt", "sub": "Goods received", "ic": "inbox", "route": "/a3solaportal/purchase-receipts"},
			{"title": "Stock Entry", "sub": "Issued to site", "ic": "transfer", "route": "/a3solaportal/stock-entries"},
			{"title": "Serial No", "sub": "Modules and inverters", "ic": "barcode", "route": "/a3solaportal/serial-numbers"},
			{"title": "Chart of Accounts", "sub": "Ledger heads", "ic": "ledger", "route": "/a3solaportal/accounts"},
			{"title": "General Ledger", "sub": "Posted transactions", "ic": "ledger", "route": "/a3solaportal/gl-entries"},
			{"title": "Customer Ledger", "sub": "Bills, receipts and balance", "ic": "ledger", "route": "/a3solaportal/reports/customer-ledger"},
			{"title": "Project Ledger", "sub": "Income, expenses and profit", "ic": "briefcase", "route": "/a3solaportal/reports/project-ledger"},
			{"title": "Journal Entry", "sub": "Accounting adjustments", "ic": "ledger", "route": "/a3solaportal/journal-entries"},
			{"title": "Receivables Ageing", "sub": "Who owes us, by how long", "ic": "wallet", "route": "/a3solaportal/reports/receivables"},
			{"title": "Trial Balance", "sub": "Debit and credit by account", "ic": "ledger", "route": "/a3solaportal/reports/trial-balance"},
			{"title": "Stock Balance", "sub": "Quantity and value in each store", "ic": "inbox", "route": "/a3solaportal/reports/stock-balance"},
		],
	},
	{
		"key": "administration",
		"label": "Administration",
		# Shown to admins only (nav_groups).
		"items": [
			{"title": "Company Details", "sub": "Profile, banks and QR codes", "ic": "bank", "route": "/a3solaportal/company-details"},
			{"title": "Users", "sub": "Admins, staff and partners", "ic": "user", "route": "/a3solaportal/users"},
			{"title": "Packages", "sub": "Systems, prices and BOMs", "ic": "package", "route": "/a3solaportal/packages"},
			{"title": "Items", "sub": "Panels, inverters, meters, papers", "ic": "box", "route": "/a3solaportal/items"},
			{"title": "Bundles", "sub": "Items sold as a set", "ic": "stack", "route": "/a3solaportal/bundles"},
			{"title": "BOMs", "sub": "What an item is built from", "ic": "ledger", "route": "/a3solaportal/boms"},
			{"title": "Roof Types", "sub": "Rates and structure BOMs", "ic": "roof", "route": "/a3solaportal/roof-types"},
			{"title": "Global Catalogue", "sub": "Import ready-made items and packages", "ic": "globe", "route": "/a3solaportal/global-catalogue"},
			{"title": "Task Assignees", "sub": "Who, when, SLA days", "ic": "clipboard", "route": "/a3solaportal/task-assignees"},
			{"title": "Dealer Management", "sub": "Each dealer's tasks and sales rights", "ic": "checklist", "route": "/a3solaportal/dealer-tasks"},
			{"title": "Event Packages", "sub": "Bill and answers to package", "ic": "ticket", "route": "/a3solaportal/event-packages"},
			{"title": "Quotation Format", "sub": "Wording, layout and preview", "ic": "sheet", "route": "/a3solaportal/quotation-format"},
			{"title": "Share Messages", "sub": "WhatsApp and email texts", "ic": "whatsapp", "route": "/a3solaportal/share-messages"},
			{"title": "Menu", "sub": "What the menu shows", "ic": "checklist", "route": "/a3solaportal/menu"},
			{"title": "Page Layout", "sub": "Hide fields and sections", "ic": "sheet", "route": "/a3solaportal/page-layout"},
			{"title": "Support", "sub": "Log in as any user", "ic": "eye", "route": "/a3solaportal/support"},
		],
	},
]

#: Menu items for admins alone: the page refuses anyone else too.
ADMIN_NAV = {"/a3solaportal/company-details", "/a3solaportal/users", "/a3solaportal/quotation-format", "/a3solaportal/packages", "/a3solaportal/task-assignees", "/a3solaportal/dealer-tasks", "/a3solaportal/event-packages", "/a3solaportal/menu", "/a3solaportal/share-messages", "/a3solaportal/page-layout", "/a3solaportal/global-catalogue", "/a3solaportal/roof-types"}
#: Menu items for dealers alone: no one else is offered them, and the page refuses anyone else too.
DEALER_NAV = {"/a3solaportal/dealer-commission", "/a3solaportal/my-profile"}
#: Menu items for our own platform staff alone ("Log in as" across every company).
PLATFORM_NAV = {"/a3solaportal/support"}

# The top bar names the signed-in user's company: their default Company, else the site's
# default. Shown with the company's logo when one is set on the Company record. The
# product name stays as a fallback for a site with no company yet.
WORKSPACE_NAME = "A3 Sola"


def user_company():
	"""(name, logo_url) for the signed-in user's company, or (fallback, None)."""
	from a3_sola.api.memberships import active_company

	company = active_company() or frappe.defaults.get_user_default("Company") or \
		frappe.defaults.get_global_default("company")
	if not company or not frappe.db.exists("Company", company):
		return WORKSPACE_NAME, None
	name, logo = frappe.db.get_value("Company", company, ["company_name", "company_logo"]) or (None, None)
	return name or company, logo or None


def require_login(landing):
	"""Send a guest to the portal sign-in and bring them back to `landing` after.

	A redirect rather than a throw, so the visitor lands on a page they can act on. Call
	at the very top of a portal page's `get_context`, before any data is read.
	"""
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = f"/a3solaportal/login?redirect-to={landing}"
		raise frappe.Redirect(302)


#: The doctype behind each menu item a partner may be shown; anything else is the company's own.
PARTNER_NAV = {
	"/a3solaportal/leads": "Lead", "/a3solaportal/consumers": "Solar Consumer",
	"/a3solaportal/site-surveys": "Site Survey", "/a3solaportal/design-estimates": "Solar Design Estimate",
	"/a3solaportal/subsidy-eligibility": "Subsidy Eligibility Check", "/a3solaportal/proposals": "Solar Proposal",
	"/a3solaportal/quotations": "Quotation", "/a3solaportal/sales-orders": "Sales Order",
	"/a3solaportal/projects": "Solar Installation",
	"/a3solaportal/installation-tasks": "Installation Task", "/a3solaportal/work-orders": "Installation Work Order",
}


def route_doctype(route):
	"""The doctype a menu item lists, or None for a page of its own (Users, Menu)."""
	if route in PARTNER_NAV:
		return PARTNER_NAV[route]
	from a3_sola.api.portal_reports import route_doctypes
	from a3_sola.www.a3solaportal.collections import COLLECTIONS

	if route in route_doctypes():
		return route_doctypes()[route]
	return (COLLECTIONS.get(route.rsplit("/", 1)[-1]) or {}).get("doctype")


def nav_groups(user=None):
	"""The menu: all of it for staff; for a partner - a dealer, a contractor - only the items
	he may read. Less, for everyone, what an admin has hidden (Administration > Menu,
	api/portal_menu), and no empty group."""
	from a3_sola.api import dealers, partner_scope
	from a3_sola.api.partner_scope import is_partner
	from a3_sola.api.portal_menu import hidden
	from a3_sola.api.portal_users import is_user_admin

	from a3_sola.api.impersonation import is_platform_staff

	off = hidden()
	dealer = "dealer" in partner_scope.partner_kinds(user)
	if not dealer:
		off = set(off) | DEALER_NAV
	if not dealers.can_release(user):
		off = set(off) | {"/a3solaportal/payment-requests"}
	if not is_platform_staff(user):
		off = set(off) | PLATFORM_NAV
	if not is_partner(user):
		admin = is_user_admin(user)
		# Staff see the pages their roles read: a page they cannot read is not offered, so
		# the menu never leads to a refusal.
		shown = lambda i: i["route"] not in off and (admin or i["route"] not in ADMIN_NAV) and (  # noqa: E731
			not route_doctype(i["route"]) or frappe.has_permission(route_doctype(i["route"]), "read", user=user))
	elif partner_scope.has_jobs(user):
		# A partner with staff jobs: every page his roles read - his own records on each.
		shown = lambda i: i["route"] not in off and i["route"] not in ADMIN_NAV and bool(  # noqa: E731
			i["route"] in DEALER_NAV or route_doctype(i["route"]) and frappe.has_permission(route_doctype(i["route"]), "read", user=user))
	else:
		shown = lambda i: i["route"] not in off and (i["route"] in DEALER_NAV or i["route"] in PARTNER_NAV and frappe.has_permission(  # noqa: E731
			PARTNER_NAV[i["route"]], "read", user=user))
	out = []
	for group in NAV_GROUPS:
		items = [i for i in group["items"] if shown(i)]
		if items:
			out.append({**group, "items": items})
	return out


def fill_shell(context, *, active_route, page_title, crumbs):
	"""Populate the shared shell: identity, navigation, breadcrumbs, page title.

	`active_route` is matched against each nav item's route to mark the current one.
	`crumbs` is a list of {"label", "href"?}; the last entry is rendered as the current
	page. The caller has already run `require_login`, so the session user is real.
	"""
	context.no_cache = 1
	context.no_index = True
	# Every page carries the CSRF token (the shell's <meta>): Sign out posts to /api/method/logout,
	# which Frappe refuses without it.
	if not context.get("csrf_token"):
		from frappe.sessions import get_csrf_token  # not "import frappe.sessions": that makes frappe a local here

		context.csrf_token = get_csrf_token()
	context.page_meta_title = page_title

	full_name, email = frappe.db.get_value(
		"User", frappe.session.user, ["full_name", "email"]
	) or (None, None)
	context.user_full_name = full_name or "there"
	context.user_email = email or frappe.session.user
	context.user_first_name = (full_name or "").split(" ")[0] or context.user_full_name

	context.workspace_name, context.workspace_logo = user_company()
	# A login in several companies switches between them in the top bar; while viewing as
	# someone, the banner says so on every page and the switcher is not offered.
	from a3_sola.api import impersonation, memberships

	context.impersonation = impersonation.current()
	from a3_sola.api.partner_scope import partner_kind

	context.is_dealer = partner_kind() == "dealer"
	companies = memberships.my_companies()
	context.companies = companies if len(companies) > 1 and not context.impersonation else []
	context.company_changed = getattr(frappe.local, "a3s_company_changed", None) and context.workspace_name
	context.nav_groups = nav_groups()
	context.active_route = active_route
	context.page_title = page_title
	context.crumbs = crumbs
	from a3_sola.api import page_layout

	context.a3s_hidden_css = page_layout.hidden_css()
	return context
