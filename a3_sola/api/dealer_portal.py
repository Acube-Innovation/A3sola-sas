# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""What a dealer sees of his own sales and commission (portal: My Commission, dashboard).

A dealer has no read on Sales Invoice, Purchase Invoice or Payment Entry, so the figures are read
here, for his own Sales Partner only, and only the fields he is meant to see: the customer's name,
the dates, the commission and where it stands. Never the invoice total, the package cost or the
margin, nor another dealer's records.
"""

import frappe
from frappe import _
from frappe.utils import flt

from a3_sola.api import dealers, partner_scope

ROUTE = "/a3solaportal/dealer-commission"
#: The dealer's word for each status (api/dealers).
LABEL = {"Pending": _("Expected"), "Accrued": _("Earned"), "Releasable": _("Ready to pay"),
	"Released": _("Being paid"), "Paid": _("Paid"), "Void": _("Cancelled")}
TONE = {"Pending": "open", "Accrued": "quotation", "Releasable": "interested", "Released": "interested",
	"Paid": "converted", "Void": "do-not-contact"}


def require_dealer(user=None):
	"""The dealer's Sales Partner; anyone else is refused."""
	user = user or frappe.session.user
	partner = dealers.partner_for(user) if "dealer" in partner_scope.partner_kinds(user) else None
	if not partner:
		frappe.throw(_("This page is for dealers."), frappe.PermissionError)
	return partner


def rows(user=None):
	"""His sales, newest first: [{customer, order, invoice, date, commission, status, label, tone}]."""
	from a3_sola.solar_crm.report.dealer_commission_register.dealer_commission_register import data

	partner = require_dealer(user)
	company = frappe.db.get_value("Sales Partner", partner, "a3s_company")
	user = user or frappe.session.user
	# His own customers' records: the customer page the portal already opens for him.
	records = dict(frappe.get_all("Solar Consumer", filters={"dealer": user, "customer": ["is", "set"]}, fields=["customer", "name"], as_list=True))
	out = []
	for r in data(frappe._dict(company=company, dealer=partner)):
		status = r.get("status") or "Pending"
		out.append({
			"customer": frappe.db.get_value("Customer", r.get("customer"), "customer_name") or r.get("customer"),
			"route": f"/a3solaportal/consumers/{records[r.get('customer')]}" if r.get("customer") in records else "",
			"order": r.get("sales_order") or "", "invoice": r.get("sales_invoice") or "", "date": r.get("posting_date"),
			"commission": flt(r.get("commission")), "status": status, "label": LABEL.get(status, status), "tone": TONE.get(status, "open")})
	return out


def summary(user=None):
	"""The four figures of the dashboard and the top of the page."""
	user = user or frappe.session.user
	partner = require_dealer(user)
	sales = rows(user)
	total = lambda *states: sum(r["commission"] for r in sales if r["status"] in states)  # noqa: E731
	leads = frappe.db.count("Lead", {"a3s_dealer": user})
	return {"leads": leads, "converted": frappe.db.count("Lead", {"a3s_dealer": user, "status": "Converted"}),
		"sales": len({r["order"] or r["invoice"] for r in sales if r["status"] != "Void"}),
		"expected": total("Pending"), "earned": total("Accrued", "Releasable", "Released"), "paid": total("Paid"),
		"partner": partner}
