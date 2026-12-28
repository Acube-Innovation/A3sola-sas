# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""What a dealer sees of his own sales and commission (portal: My Commission, dashboard).

A dealer has no read on Sales Invoice, Purchase Invoice or Payment Entry, so the figures are read
here, for his own Sales Partner only, and only the fields he is meant to see: the customer's name,
the dates, the commission and where it stands. Never the invoice total, the package cost or the
margin, nor another dealer's records.
"""

import re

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


# ------------------------------------------------------------------ his bills and payment requests
BILL_TYPES = ("application/pdf", "image/png", "image/jpeg")
MAX_BILL_BYTES = 5 * 1024 * 1024
BILL_TONE = {"Under review": "quotation", "Approved": "interested", "Payment requested": "interested",
	"Payment approved": "interested", "Paid": "converted"}


def _own_supplier(user=None):
	"""(Supplier, company) of the dealer; anyone else is refused."""
	sp = frappe.db.get_value("Sales Partner", require_dealer(user), ["a3s_supplier", "a3s_company"], as_dict=True)
	if not sp or not sp.a3s_supplier:
		frappe.throw(_("Your supplier account is not set up yet. Ask the company to finish your onboarding."))
	return sp.a3s_supplier, sp.a3s_company


def bills(user=None):
	"""His Purchase Invoices (his commission invoices and the bills he sent), newest first, with
	where each stands and whether he can ask for payment: only the fields he is meant to see."""
	supplier, company = _own_supplier(user)
	pis = frappe.get_all("Purchase Invoice", filters={"supplier": supplier, "company": company, "docstatus": ["<", 2]},
		fields=["name", "posting_date", "bill_no", "grand_total", "outstanding_amount", "docstatus"], order_by="creation desc", limit=100)
	names = [p.name for p in pis]
	commission = {r.parent for r in frappe.get_all("Purchase Invoice Item", filters={"parent": ["in", names], "a3s_commission_si": ["is", "set"]}, fields=["parent"])} if names else set()
	requests = {}
	for r in frappe.get_all("Payment Request", filters={"reference_doctype": "Purchase Invoice", "reference_name": ["in", names], "docstatus": ["<", 2]},
			fields=["reference_name", "docstatus"], order_by="creation") if names else []:
		requests[r.reference_name] = r.docstatus
	out = []
	for p in pis:
		asked = requests.get(p.name)
		if p.docstatus == 0:
			status = "Under review"
		elif flt(p.outstanding_amount) <= 0.005:
			status = "Paid"
		elif asked is None:
			status = "Approved"
		else:
			status = "Payment approved" if asked == 1 else "Payment requested"
		out.append({"name": p.name, "date": p.posting_date, "kind": _("Commission") if p.name in commission else _("Bill"),
			"bill_no": p.bill_no or "", "amount": flt(p.grand_total), "due": flt(p.outstanding_amount) if p.docstatus == 1 else 0.0,
			"status": status, "label": _(status), "tone": BILL_TONE[status], "can_request": status == "Approved"})
	return out


@frappe.whitelist(methods=["POST"])
def submit_bill(bill_no, bill_date, amount, description):
	"""A bill for materials he bought: a draft Purchase Invoice on his own Supplier, with the bill
	attached. Accounts checks and submits it; nothing is booked before that."""
	supplier, company = _own_supplier()
	bill_no = (bill_no or "").strip()
	description = (description or "").strip()
	amount = flt(amount)
	if not bill_no or not description:
		frappe.throw(_("Enter the bill number and what it is for."))
	if amount <= 0:
		frappe.throw(_("The amount must be more than zero."))
	if not bill_date or frappe.utils.getdate(bill_date) > frappe.utils.getdate():
		frappe.throw(_("The bill date cannot be in the future."))
	if frappe.db.exists("Purchase Invoice", {"supplier": supplier, "bill_no": bill_no, "docstatus": ["<", 2]}):
		frappe.throw(_("You have already sent bill {0}.").format(bill_no))
	upload = (frappe.request.files or {}).get("file") if frappe.request else None
	if not upload:
		frappe.throw(_("Attach the bill (PDF, PNG or JPEG)."))
	content = upload.stream.read()
	if len(content) > MAX_BILL_BYTES:
		frappe.throw(_("The bill is larger than 5MB."))
	if (upload.content_type or "").split(";")[0] not in BILL_TYPES:
		frappe.throw(_("Attach the bill as a PDF, PNG or JPEG."))
	expense = frappe.get_cached_value("Company", company, "default_expense_account")
	if not expense:
		frappe.throw(_("The company has no default expense account yet. Ask the company to set it."))
	pi = frappe.get_doc({"doctype": "Purchase Invoice", "company": company, "supplier": supplier, "bill_no": bill_no,
		"bill_date": bill_date, "remarks": _("Sent by the dealer from the portal."),
		"items": [{"item_name": description[:140], "description": description, "qty": 1, "rate": amount, "expense_account": expense}]})
	pi.insert(ignore_permissions=True)
	frappe.get_doc({"doctype": "File", "file_name": upload.filename, "content": content, "is_private": 1,
		"attached_to_doctype": "Purchase Invoice", "attached_to_name": pi.name}).insert(ignore_permissions=True)
	return {"name": pi.name}


@frappe.whitelist(methods=["POST"])
def request_payment(invoice):
	"""Ask the company to pay what is open on one of his approved invoices: a draft Outward Payment
	Request, which Accounts submits to approve and then pays by a Payment Entry."""
	supplier, company = _own_supplier()
	# Accounts cannot pay without the bank account, and no PAN means TDS at the higher rate.
	if {"PAN", "Bank details"} & set(dealers.missing(dealers.details(frappe.session.user))):
		frappe.throw(_("Add your PAN and bank details in My Profile to request payment."))
	pi = frappe.db.get_value("Purchase Invoice", invoice, ["name", "supplier", "company", "docstatus", "outstanding_amount", "currency"], as_dict=True)
	if not pi or pi.supplier != supplier or pi.company != company:
		frappe.throw(_("That invoice is not yours."), frappe.PermissionError)
	if pi.docstatus != 1 or flt(pi.outstanding_amount) <= 0.005:
		frappe.throw(_("Nothing is waiting to be paid on this invoice."))
	if frappe.db.exists("Payment Request", {"reference_doctype": "Purchase Invoice", "reference_name": pi.name, "docstatus": ["<", 2]}):
		frappe.throw(_("You have already asked for payment on this invoice."))
	pr = frappe.get_doc({"doctype": "Payment Request", "payment_request_type": "Outward", "company": company, "party_type": "Supplier",
		"party": supplier, "reference_doctype": "Purchase Invoice", "reference_name": pi.name, "grand_total": pi.outstanding_amount,
		"currency": pi.currency, "subject": _("Payment request for {0}").format(pi.name)})
	pr.insert(ignore_permissions=True)
	return {"name": pr.name}


# ------------------------------------------------------------------ his own details
PROFILE_ROUTE = "/a3solaportal/my-profile"


@frappe.whitelist(methods=["POST"])
def save_profile(data):
	"""The dealer saves his own business details, onto the records the Users page keeps.
	Whose they are comes from the session, never from the request."""
	partner = require_dealer()
	data = frappe._dict(frappe.parse_json(data) or {})
	user = frappe.session.user
	current = frappe.db.get_value("Sales Partner", partner, ["logo", "a3s_company"], as_dict=True)
	logo = data.get("logo")
	if logo and logo != current.logo and not frappe.db.exists("File", {"file_url": logo, "owner": user}):
		frappe.throw(_("Upload the logo again."), frappe.PermissionError)
	# A PAN, right or wrong, takes the dealer off the higher no-PAN TDS rate, so its form is checked.
	pan = (data.get("pan") or "").strip().upper()
	if pan and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan):
		frappe.throw(_("Enter the PAN as on the card, like ABCDE1234F."))
	# A field left out of the request keeps what is saved: save() blanks PAN and GSTIN otherwise.
	merged = dealers.details(user)
	merged.update({k: data[k] for k in dealers.FIELDS if k in data})
	dealers.save(user, merged, current.a3s_company)
	return {"missing": dealers.missing(dealers.details(user))}
