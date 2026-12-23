# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A dealer's monthly commission statement: his sales of the month and where each commission
stands, as a PDF he can keep (api/dealer_portal reads his own records; nothing else is shown)."""

import re
from datetime import date

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, formatdate, get_first_day, get_last_day, getdate
from frappe.utils.pdf import get_pdf

from a3_sola.api import dealer_portal


def months(count=12):
	"""The last `count` months, newest first: [(YYYY-MM, 'December 2026')]."""
	today, out = date.today(), []
	y, m = today.year, today.month
	for _i in range(count):
		out.append((f"{y}-{m:02d}", formatdate(date(y, m, 1), "MMMM yyyy")))
		y, m = (y - 1, 12) if m == 1 else (y, m - 1)
	return out


def month_of(value):
	if not (value or "").strip():
		return months(1)[0][0]
	if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", value.strip()):
		frappe.throw(_("Choose a month."))
	return value.strip()


def context(month, user=None):
	user = user or frappe.session.user
	partner = dealer_portal.require_dealer(user)
	first = getdate(month + "-01")
	last = get_last_day(first)
	sales = [r for r in dealer_portal.rows(user) if r["date"] and first <= getdate(r["date"]) <= last and r["status"] != "Void"]
	money = lambda v: fmt_money(v, currency="INR")  # noqa: E731
	by = lambda *s: sum(r["commission"] for r in sales if r["status"] in s)  # noqa: E731
	return {"title": formatdate(first, "MMMM yyyy"), "dealer": frappe.db.get_value("Sales Partner", partner, "partner_name"),
		"company": frappe.db.get_value("Company", frappe.db.get_value("Sales Partner", partner, "a3s_company"), "company_name") or "",
		"printed": formatdate(frappe.utils.today()),
		"rows": [{**r, "date_text": formatdate(r["date"]), "amount_text": money(r["commission"])} for r in sales],
		"totals": [(_("Expected"), money(by("Pending"))), (_("Earned"), money(by("Accrued", "Releasable"))),
			(_("Being paid"), money(by("Released"))), (_("Paid"), money(by("Paid"))), (_("Total commission"), money(by("Pending", "Accrued", "Releasable", "Released", "Paid")))]}


def html(month, user=None):
	return frappe.render_template("a3_sola/templates/print/dealer_statement.html", {"f": context(month, user)})


@frappe.whitelist()
def pdf(month=None, download=0):
	"""The signed-in dealer's statement for `month` (YYYY-MM, default this month)."""
	month = month_of(month)
	frappe.local.response.filename = f"Commission Statement {month}.pdf"
	frappe.local.response.filecontent = get_pdf(html(month), {"margin-top": "15mm", "margin-bottom": "15mm"})
	frappe.local.response.type = "download" if cint(download) else "pdf"
