# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Who may open the ERPNext desk.

A tenant on Starter or Growth works in the A3 Sola portal only. The desk behind it is run
by Acube: your own staff carry no tenant stamp (or hold a platform role) and keep it. A
tenant user who reaches /app - Frappe's login sending a System User to /app/home, the
set-password page, an old bookmark - is sent to the portal dashboard instead.

Only the desk pages are closed. The portal itself calls the same API, so /api stays open
and permissions there are unchanged.
"""

import frappe
from frappe import _

from a3_sola.api.entitlements import INTERNAL_PLATFORM_ROLES, TENANT_FIELD

#: Plans whose users may open the desk. A plan not listed here is portal-only.
DESK_PLANS = ("enterprise",)
DESK_PATHS = ("/app", "/desk")
#: Desk pages a portal-only user may still be sent to (the suspension notice).
ALLOWED = ("/app/subscription-suspended",)
PORTAL_HOME = "/a3solaportal/dashboard"
NEVER_PORTAL_ONLY = set(INTERNAL_PLATFORM_ROLES) | {"Administrator"}


def portal_only(user=None):
	"""True when this user belongs to a tenant whose plan does not include the desk."""
	user = user or frappe.session.user
	if not user or user in ("Guest", "Administrator"):
		return False
	tenant = frappe.db.get_value("User", user, TENANT_FIELD)
	if not tenant:
		return False
	if set(frappe.get_roles(user)) & NEVER_PORTAL_ONLY:
		return False
	plan = (frappe.db.get_value("Tenant", tenant, "plan_code") or "").strip().lower()
	return plan not in DESK_PLANS


def is_desk_path(path):
	path = (path or "").rstrip("/") or "/"
	if any(path == p or path.startswith(p + "/") for p in ALLOWED):
		return False
	return any(path == p or path.startswith(p + "/") for p in DESK_PATHS)


def redirect_from_desk(context):
	"""`update_website_context`: send a portal-only user from the desk to the portal.

	Raised here rather than in `before_request`, because Frappe turns a `frappe.Redirect`
	into a real redirect only while it is rendering a page.
	"""
	request = getattr(frappe.local, "request", None)
	if not request:
		return
	# "/" renders the desk too when Website Settings' home page is "app": the URL says
	# "/" but the page drawn is "app", so check the page as well as the URL.
	rendered = "/" + (context.get("path") or "").lstrip("/")
	if not (is_desk_path(request.path) or is_desk_path(rendered)):
		return
	if not portal_only(frappe.session.user):
		return
	frappe.flags.redirect_location = PORTAL_HOME
	raise frappe.Redirect(302)



from frappe.website.page_renderers.template_page import TemplatePage  # noqa: E402

DENIED_PAGE = "a3solaportal/no-access"


#: Administrator is held to no company, so the portal is closed to it: it would show every
#: tenant's records. Users stays open, to "Log in as" a company's user. The desk is not touched.
ADMIN_PAGES = ("a3solaportal/users", "a3solaportal/login", "a3solaportal/set-password")
#: The portal's own endpoints (its PDFs and data) are closed with it, except these.
ADMIN_METHODS = ("a3_sola.api.portal_users.", "a3_sola.api.portal_share.shared_pdf")
ADMIN_REFUSAL = "Administrator cannot use the portal. Sign in with a company account."


def closed_to_administrator(path):
	"""Whether Administrator is refused this portal page or endpoint."""
	path = (path or "").strip("/")
	if path == "a3solaportal" or path.startswith("a3solaportal/"):
		return not any(path == p or path.startswith(p + "/") for p in ADMIN_PAGES)
	method = path.rpartition("method/")[2]
	return method.startswith("a3_sola.api.portal_") and not method.startswith(ADMIN_METHODS)


def keep_administrator_out():
	"""`before_request`, for the endpoints; the pages are refused in PortalPage, in the portal."""
	request = getattr(frappe.local, "request", None)
	if request and frappe.session.user == "Administrator" and "/method/" in request.path \
			and closed_to_administrator(request.path):
		frappe.throw(_(ADMIN_REFUSAL), frappe.PermissionError)


class PortalPage(TemplatePage):
	"""`page_renderer`: a portal page that is refused stays in the portal.

	Frappe answers a PermissionError with its own "Not Permitted" page, whose Login button
	and user menu lead to the ERPNext login and the desk. A portal page is rendered as
	usual; if it is refused, the portal's own no-access page is drawn in its place.
	"""

	def can_render(self):
		return (self.path == "a3solaportal" or self.path.startswith("a3solaportal/")) and super().can_render()

	def render(self):
		try:
			if frappe.session.user == "Administrator" and closed_to_administrator(self.path):
				raise frappe.PermissionError(_(ADMIN_REFUSAL))
			return super().render()
		except frappe.PermissionError as e:
			if frappe.session.user == "Guest":
				raise
			frappe.flags.a3s_denied_reason = str(e or "").strip()
			frappe.local.message_log = []
			return TemplatePage(DENIED_PAGE, 403).render()
