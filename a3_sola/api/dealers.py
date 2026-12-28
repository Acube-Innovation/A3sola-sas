# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A dealer's business records, on ERPNext's own doctypes (no new DocType).

A Dealer login is a User. For commission ERPNext needs a Sales Partner, and to pay him a
Supplier. Saving a Dealer on the Users page makes and keeps both, linked back to the user:

* Sales Partner - the company name, logo, and the Address (phone, street) linked to it;
* Supplier      - PAN, GSTIN, the TDS category for commission, and the bank account paid to.

Sales Orders and invoices find the partner through `partner_for` (stamp_partner, below).
"""

import json
import os

import frappe
from frappe import _
from frappe.model.rename_doc import rename_doc
from frappe.utils import cint, flt

from a3_sola.api.portal_users import require_admin

FIELDS = ("company_name", "phone", "address_line1", "city", "state", "pincode", "pan", "gstin", "logo",
	"bank_name", "account_holder", "account_no", "ifsc")
#: The ERPNext field each document keeps its sales partner in.
PARTNER_FIELD = {"Quotation": "referral_sales_partner", "Sales Order": "sales_partner", "Sales Invoice": "sales_partner"}
LOGO_MAGIC = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpg"))
MAX_LOGO_BYTES = 2 * 1024 * 1024


def partner_for(user):
	"""The Sales Partner of a dealer login, or None."""
	return user and frappe.db.get_value("Sales Partner", {"a3s_user": user}, "name")


def details(user):
	"""What the Users page shows when a dealer is edited: his saved business details."""
	partner = partner_for(user)
	if not partner:
		return {}
	sp = frappe.db.get_value("Sales Partner", partner, ["partner_name", "logo", "a3s_supplier"], as_dict=True)
	out = {"company_name": sp.partner_name, "logo": sp.logo or ""}
	address = _address_of(partner)
	addr = address and frappe.db.get_value("Address", address, ["phone", "address_line1", "city", "state", "pincode"], as_dict=True)
	out.update(addr or {})
	# save() fills blanks with placeholders; they are not details the dealer gave.
	if out.get("city") == "-":
		out["city"] = ""
	if out.get("address_line1") == sp.partner_name:
		out["address_line1"] = ""
	if sp.partner_name == frappe.db.get_value("User", user, "full_name"):
		out["company_name"] = ""
	if sp.a3s_supplier:
		out.update(frappe.db.get_value("Supplier", sp.a3s_supplier, ["pan", "gstin"], as_dict=True) or {})
		bank = _bank_account(sp.a3s_supplier)
		if bank:
			out.update({"bank_name": bank.bank, "account_holder": bank.account_name, "account_no": bank.bank_account_no,
				"ifsc": bank.branch_code})
	return {k: v or "" for k, v in out.items()}


#: What a dealer's profile needs to be complete. GSTIN and the business name are not here:
#: an unregistered or individual dealer has neither.
REQUIRED = (("Phone", ("phone",)), ("Address", ("address_line1", "city")), ("PAN", ("pan",)),
	("Bank details", ("account_no", "ifsc")), ("Logo", ("logo",)))


def missing(saved):
	"""The labels still to be filled in, from what `details` returned."""
	return [label for label, keys in REQUIRED if not all((saved or {}).get(k) for k in keys)]


def _address_of(partner):
	"""The partner's own Address, by its link: a title is not unique, and the dealer chooses his name."""
	return frappe.db.get_value("Dynamic Link", {"parenttype": "Address", "link_doctype": "Sales Partner",
		"link_name": partner}, "parent")


def _bank_account(supplier):
	rows = frappe.get_all("Bank Account", filters={"party_type": "Supplier", "party": supplier},
		fields=["name", "bank", "account_name", "bank_account_no", "branch_code"], limit=1)
	return rows[0] if rows else None


def save(user, data, company):
	"""Make or update the dealer's Sales Partner, Address, Supplier and bank account.
	Called from portal_users.save_user for a Dealer, after the User is saved."""
	d = frappe._dict(json.loads(data) if isinstance(data, str) else (data or {}))
	d = frappe._dict({k: (d.get(k) or "").strip() for k in FIELDS})
	user_doc = frappe.get_doc("User", user)
	name = d.company_name or user_doc.full_name or user
	pan = d.pan.upper()
	partner = partner_for(user)
	supplier = frappe.db.get_value("Sales Partner", partner, "a3s_supplier") if partner else None
	supplier = _save_supplier(supplier, name, pan, d.gstin.upper(), bool(d.company_name), company)
	partner = _save_partner(partner, user, name, d.logo, supplier, company)
	if any(d.get(k) for k in ("phone", "address_line1", "city", "state", "pincode")):
		_save_address(partner, supplier, name, d, user_doc, company)
	if d.account_no:
		_save_bank(supplier, d)
	return partner


def _save_supplier(name, title, pan, gstin, is_company, company):
	doc = frappe.get_doc("Supplier", name) if name and frappe.db.exists("Supplier", name) else frappe.new_doc("Supplier")
	doc.supplier_name = title
	doc.supplier_type = "Company" if is_company else "Individual"
	doc.pan, doc.gstin = pan or None, gstin or None
	if not doc.get("supplier_group"):
		doc.supplier_group = frappe.db.get_value("Supplier Group", {"is_group": 0}, "name") or "All Supplier Groups"
	doc.tax_withholding_category = _tds_category(doc.supplier_type, bool(pan))
	if doc.meta.has_field("company") and company:
		doc.company = company
	doc.save(ignore_permissions=True) if doc.get("name") and not doc.is_new() else doc.insert(ignore_permissions=True)
	return doc.name


def _tds_category(supplier_type, has_pan):
	"""ERPNext ships these for commission. No PAN means the higher rate applies."""
	kind = "Company" if supplier_type == "Company" else "Individual"
	name = "Commission / Brokerage - No PAN / Invalid PAN" if not has_pan else f"Commission / Brokerage - {kind}"
	return name if frappe.db.exists("Tax Withholding Category", name) else None


def _save_partner(name, user, title, logo, supplier, company):
	if name and title != name:
		name = _rename_partner(name, title)
	doc = frappe.get_doc("Sales Partner", name) if name else frappe.new_doc("Sales Partner")
	doc.partner_name = title
	doc.partner_type = doc.get("partner_type") or "Channel Partner"
	doc.territory = doc.get("territory") or frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
	doc.commission_rate = doc.get("commission_rate") or 0  # the package decides the commission (api/dealer_commission)
	doc.logo = logo or doc.get("logo")
	doc.a3s_user, doc.a3s_supplier, doc.a3s_company = user, supplier, company
	doc.save(ignore_permissions=True) if name else doc.insert(ignore_permissions=True)
	return doc.name


def _rename_partner(old, new):
	"""Sales Partner is named by its partner_name, so a new name is a rename; the address follows."""
	if frappe.db.exists("Sales Partner", new) not in (None, old):
		frappe.throw(_("The name {0} is already in use. Enter a different business name.").format(new))
	new = rename_doc("Sales Partner", old, new, force=True, ignore_permissions=True, show_alert=False)
	address = _address_of(new)  # the rename carried the link over
	if address:
		line = frappe.db.get_value("Address", address, "address_line1")
		frappe.db.set_value("Address", address, {"address_title": new, "address_line1": new if line == old else line})
	return new


def _save_address(partner, supplier, title, d, user_doc, company):
	existing = _address_of(partner)
	doc = frappe.get_doc("Address", existing) if existing else frappe.new_doc("Address")
	doc.address_title, doc.address_type = partner, "Office"
	doc.address_line1 = d.address_line1 or title
	doc.city, doc.state, doc.pincode, doc.phone = d.city or "-", d.state or None, d.pincode or None, d.phone or None
	doc.email_id = user_doc.name
	doc.country = doc.get("country") or frappe.db.get_single_value("System Settings", "country") or "India"
	if not existing:
		doc.append("links", {"link_doctype": "Sales Partner", "link_name": partner})
		doc.append("links", {"link_doctype": "Supplier", "link_name": supplier})
	if doc.meta.has_field("company") and company:
		doc.company = company
	doc.save(ignore_permissions=True) if existing else doc.insert(ignore_permissions=True)


def _save_bank(supplier, d):
	bank = d.bank_name or "Unnamed Bank"  # not "Bank": exists("Bank", "Bank") reads as a Single, so it is never made
	if not frappe.db.exists("Bank", bank):
		frappe.get_doc({"doctype": "Bank", "bank_name": bank}).insert(ignore_permissions=True)
	existing = _bank_account(supplier)
	doc = frappe.get_doc("Bank Account", existing.name) if existing else frappe.new_doc("Bank Account")
	doc.account_name = d.account_holder or supplier
	doc.bank, doc.bank_account_no, doc.branch_code = bank, d.account_no, d.ifsc or None
	doc.party_type, doc.party = "Supplier", supplier
	doc.save(ignore_permissions=True) if existing else doc.insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def upload_logo():
	"""A dealer's logo image (his own, or an admin's upload for him); returns its URL."""
	from a3_sola.api import partner_scope

	if "dealer" not in partner_scope.partner_kinds(frappe.session.user):
		require_admin()
	upload = (frappe.request.files or {}).get("file") if frappe.request else None
	if not upload:
		frappe.throw(_("No file was sent."), frappe.ValidationError)
	content = upload.stream.read()
	if len(content) > MAX_LOGO_BYTES:
		frappe.throw(_("The logo is larger than 2MB."), frappe.ValidationError)
	# By the bytes, not the sender's content type: the file is public.
	ext = next((e for magic, e in LOGO_MAGIC if content.startswith(magic)), None)
	if not ext:
		frappe.throw(_("Choose a PNG or JPEG image."), frappe.ValidationError)
	stem = os.path.splitext(os.path.basename(upload.filename or ""))[0] or "logo"
	doc = frappe.get_doc({"doctype": "File", "file_name": f"{stem}.{ext}", "content": content, "is_private": 0})
	doc.insert(ignore_permissions=True)
	return {"file_url": doc.file_url, "file_name": doc.file_name}


# ------------------------------------------------------------------ the dealer on the sale
def dealer_user_of(doc):
	"""The dealer login behind a quotation, order or invoice: its lead's, else its customer's."""
	if doc.doctype == "Quotation" and doc.get("quotation_to") == "Lead" and doc.get("party_name"):
		return frappe.db.get_value("Lead", doc.party_name, "a3s_dealer")
	customer = doc.get("customer") or (doc.get("party_name") if doc.get("quotation_to") == "Customer" else None)
	if not customer:
		return None
	return frappe.db.get_value("Solar Consumer", {"customer": customer, "dealer": ["is", "set"]}, "dealer")


def stamp_partner(doc, method=None):
	"""before_validate on Quotation, Sales Order, Sales Invoice: a dealer's customer's documents
	carry the dealer's Sales Partner, so ERPNext's own commission fields and reports see him.
	An order made from a quotation already carries it; a partner a person chose is kept."""
	field = PARTNER_FIELD.get(doc.doctype)
	if not field or not doc.meta.has_field(field) or doc.get(field):
		return
	partner = partner_for(dealer_user_of(doc))
	if partner:
		doc.set(field, partner)


# ------------------------------------------------------------------ the commission on the sale
def snapshot_order(doc, method=None):
	"""Sales Order validate: a dealer's order fixes his commission once, from its quotation(s), so a
	package edited later does not change a sold deal."""
	from a3_sola.api import dealer_commission

	if not doc.get("sales_partner"):
		return
	if flt(doc.get("a3s_commission_amount")):
		before = doc.get_doc_before_save()
		if before and flt(before.get("a3s_commission_amount")) != flt(doc.a3s_commission_amount) and not can_release():
			frappe.throw(_("Only an Accounts Manager can change the dealer commission."), title=_("Commission"))
		if doc.docstatus == 1:  # total_commission is not editable after submit
			doc.db_set("total_commission", doc.a3s_commission_amount, update_modified=False)
		else:
			doc.total_commission = doc.a3s_commission_amount
		return
	quotes = {i.prevdoc_docname for i in doc.get("items") or [] if i.get("prevdoc_docname")}
	amount = sum(dealer_commission.quoted_amount(frappe.get_doc("Quotation", q)) for q in quotes if frappe.db.exists("Quotation", q))
	doc.a3s_commission_amount = doc.total_commission = flt(amount, 2)


def order_of(invoice):
	"""The Sales Order an invoice bills: its own line's, else its billing plan's (milestone invoices)."""
	order = next((i.sales_order for i in invoice.get("items") or [] if i.get("sales_order")), None)
	plan = invoice.get("solar_billing_plan")
	return order or (plan and frappe.db.get_value("Solar Billing Plan", plan, "sales_order")) or None


def snapshot_invoice(doc, method=None):
	"""Sales Invoice validate: its share of the order's commission, by its part of the order's value
	and never more than the order has left. ERPNext's own commission fields show it, so its
	Sales Partner reports agree (the rate is the amount over what is eligible)."""
	if not doc.get("sales_partner") or doc.get("is_return") or doc.docstatus != 0:
		return
	order = order_of(doc)
	if not order:
		return
	total, so_total = frappe.db.get_value("Sales Order", order, ["a3s_commission_amount", "base_grand_total"])
	given = frappe.db.sql("""select ifnull(sum(si.a3s_commission_amount), 0) from `tabSales Invoice` si
		where si.docstatus = 1 and si.name != %(name)s and ifnull(si.a3s_commission_status, '') != 'Void'
		and (exists (select 1 from `tabSales Invoice Item` i where i.parent = si.name and i.sales_order = %(order)s)
			or si.solar_billing_plan in (select p.name from `tabSolar Billing Plan` p where p.sales_order = %(order)s))""",
		{"name": doc.name or "", "order": order})[0][0]
	share = flt(total) * flt(doc.base_grand_total) / flt(so_total) if flt(so_total) else 0
	amount = flt(max(min(share, flt(total) - flt(given)), 0), 2)
	doc.a3s_commission_amount = doc.total_commission = amount
	eligible = flt(doc.get("amount_eligible_for_commission"))
	doc.commission_rate = flt(amount / eligible * 100, 6) if eligible else 0
	doc.a3s_commission_status = "Pending" if amount else ""


# ------------------------------------------------------------------ accrual, release and payout
RELEASERS = ("Accounts Manager", "System Manager")
OPEN = ("Pending", "Accrued", "Releasable")


def _account(company, name, parent_name=None):
	"""The company's account called `name`; made under `parent_name` when it is the accrual account."""
	found = frappe.db.get_value("Account", {"company": company, "account_name": name, "is_group": 0}, "name")
	if found or not parent_name:
		return found
	parent = frappe.db.get_value("Account", {"company": company, "account_name": parent_name, "is_group": 1}, "name")
	if not parent:
		return None
	return frappe.get_doc({"doctype": "Account", "account_name": name, "parent_account": parent, "company": company}
		).insert(ignore_permissions=True).name


def accounts(company):
	"""(expense, accrued) ledger accounts of dealer commission for a company."""
	expense = _account(company, "Commission on Sales")
	accrued = _account(company, "Commission Accrued", "Current Liabilities")
	if not (expense and accrued):
		frappe.throw(_("{0} has no Commission on Sales or Current Liabilities account to book the dealer commission on. "
			"Ask your accountant to map them.").format(company), title=_("Commission Accounts"))
	return expense, accrued


def accrue(doc, method=None):
	"""Sales Invoice submit: the commission is earned with the sale, so it is booked now -
	Dr Commission on Sales, Cr Commission Accrued - and the invoice's status becomes Accrued."""
	amount = flt(doc.get("a3s_commission_amount"))
	if not doc.get("sales_partner") or doc.get("is_return") or amount <= 0:
		return
	expense, accrued = accounts(doc.company)
	cost_center = frappe.get_cached_value("Company", doc.company, "cost_center")
	je = frappe.get_doc({"doctype": "Journal Entry", "voucher_type": "Journal Entry", "company": doc.company,
		"posting_date": doc.posting_date, "user_remark": _("Dealer commission accrued on {0}").format(doc.name),
		"accounts": [
			{"account": expense, "debit_in_account_currency": amount, "cost_center": cost_center},
			{"account": accrued, "credit_in_account_currency": amount, "cost_center": cost_center}]})
	je.insert(ignore_permissions=True)
	je.submit()
	doc.db_set({"a3s_commission_je": je.name, "a3s_commission_status": "Accrued"}, update_modified=False)


def guard_cancel(doc, method=None):
	"""Sales Invoice before_cancel: a released commission is already an invoice to the dealer."""
	if doc.get("a3s_commission_status") in ("Released", "Paid"):
		frappe.throw(_("The dealer commission on this invoice is already released ({0}). Cancel or return that Purchase "
			"Invoice first.").format(doc.get("a3s_commission_pi") or doc.name), title=_("Commission Released"))


def sync_invoice(name):
	"""Bring a sale's commission status in line with the payments: Accrued until the customer has
	paid in full (then Releasable); Released until the dealer's invoice is paid (then Paid)."""
	si = frappe.db.get_value("Sales Invoice", name, ["docstatus", "outstanding_amount", "a3s_commission_status", "a3s_commission_pi"], as_dict=True)
	if not si or si.docstatus != 1:
		return
	new = si.a3s_commission_status
	if new in ("Accrued", "Releasable"):
		new = "Releasable" if flt(si.outstanding_amount) <= 0.005 else "Accrued"
	elif new in ("Released", "Paid") and si.a3s_commission_pi:
		pi = frappe.db.get_value("Purchase Invoice", si.a3s_commission_pi, ["docstatus", "outstanding_amount"], as_dict=True)
		new = "Paid" if pi and pi.docstatus == 1 and flt(pi.outstanding_amount) <= 0.005 else "Released"
	if new != si.a3s_commission_status:
		frappe.db.set_value("Sales Invoice", name, "a3s_commission_status", new, update_modified=False)
		if new == "Paid":
			notify_dealer(name, new)


def sync_payment(doc, method=None):
	"""Payment Entry submit / cancel: the invoices it pays, customer's or dealer's commission one."""
	for row in doc.get("references") or []:
		if row.reference_doctype == "Sales Invoice":
			sync_invoice(row.reference_name)
		elif row.reference_doctype == "Purchase Invoice":
			si = frappe.db.get_value("Purchase Invoice Item", {"parent": row.reference_name, "a3s_commission_si": ["is", "set"]}, "a3s_commission_si")
			if si:
				sync_invoice(si)


def release_cancelled(doc, method=None):
	"""Purchase Invoice cancel: a cancelled commission invoice puts its sale back to Accrued."""
	for si in {i.a3s_commission_si for i in doc.get("items") or [] if i.get("a3s_commission_si")}:
		frappe.db.set_value("Sales Invoice", si, {"a3s_commission_pi": None, "a3s_commission_status": "Accrued"}, update_modified=False)
		sync_invoice(si)


def void_invoice(doc, method=None):
	"""Sales Invoice cancel: the accrual is reversed and the commission is void."""
	if doc.get("a3s_commission_status") not in OPEN:
		return
	if doc.get("a3s_commission_je") and frappe.db.get_value("Journal Entry", doc.a3s_commission_je, "docstatus") == 1:
		frappe.get_doc("Journal Entry", doc.a3s_commission_je).cancel()
	doc.db_set("a3s_commission_status", "Void", update_modified=False)


def can_release(user=None):
	return bool(set(frappe.get_roles(user)) & set(RELEASERS))


def release_context(doc):
	"""What the invoice page shows of its commission: the status, and the Release button when allowed."""
	status = doc.get("a3s_commission_status")
	if not status:
		return None
	return {"status": status, "amount": flt(doc.get("a3s_commission_amount")), "pi": doc.get("a3s_commission_pi"),
		"can_release": can_release() and status in ("Accrued", "Releasable"), "ready": status == "Releasable",
		"invoice": doc.name, "pay": _payable(doc) if can_release() else None}


def commission_invoice_context(pi):
	"""The dealer's commission Purchase Invoice page: the same header and payment button as its sale."""
	si_name = frappe.db.get_value("Purchase Invoice Item", {"parent": pi.name, "a3s_commission_si": ["is", "set"]}, "a3s_commission_si")
	if not si_name or not can_release():
		return None
	si = frappe.get_doc("Sales Invoice", si_name)
	return {"status": si.a3s_commission_status, "amount": flt(si.a3s_commission_amount), "pi": None, "can_release": False,
		"ready": False, "invoice": si.name, "pay": _payable(si)}


def _payable(si):
	"""Who is paid next on this sale: the customer (invoice open) or the dealer (commission invoice open)."""
	if si.docstatus != 1:
		return None
	if flt(si.outstanding_amount) > 0.005:
		return {"party": "customer", "label": _("Record customer payment"), "amount": flt(si.outstanding_amount)}
	pi = si.get("a3s_commission_pi")
	left = frappe.db.get_value("Purchase Invoice", pi, "outstanding_amount") if pi else 0
	if flt(left) > 0.005 and si.a3s_commission_status == "Released":
		return {"party": "dealer", "label": _("Record dealer payment"), "amount": flt(left)}
	return None


@frappe.whitelist(methods=["POST"])
def record_payment(invoice, reference_no, reference_date=None):
	"""Pay what is open next on a dealer's sale: the customer's invoice, then the dealer's commission
	invoice. Makes and submits a Payment Entry for the full outstanding amount."""
	if not can_release():
		frappe.throw(_("Only Accounts Managers can record a payment."), frappe.PermissionError)
	if not (reference_no or "").strip():
		frappe.throw(_("Enter the payment's reference number (cheque, UTR or receipt)."))
	si = frappe.get_doc("Sales Invoice", invoice)
	si.check_permission("write")
	due = _payable(si)
	if not due:
		frappe.throw(_("Nothing is waiting to be paid on this sale."))
	target = ("Sales Invoice", si.name) if due["party"] == "customer" else ("Purchase Invoice", si.a3s_commission_pi)
	return {"payment_entry": _pay(target, reference_no, reference_date), "party": due["party"]}


def is_dealer_bill(doc_or_name):
	"""A Purchase Invoice on a dealer's Supplier: his commission invoice or a bill he sent."""
	supplier = doc_or_name.get("supplier") if hasattr(doc_or_name, "get") else frappe.db.get_value("Purchase Invoice", doc_or_name, "supplier")
	return bool(supplier and frappe.db.exists("Sales Partner", {"a3s_supplier": supplier}))


def _pay(target, reference_no, reference_date=None):
	"""Make and submit the Payment Entry for the full outstanding amount of (doctype, name); an open
	Payment Request on it is linked by ERPNext and marked Paid."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	pe = get_payment_entry(*target)
	pe.reference_no = reference_no.strip()
	pe.reference_date = reference_date or frappe.utils.today()
	pe.insert()
	pe.submit()
	return pe.name


# ------------------------------------------------------------------ dealers' payment requests (Accounts)
def _request(name):
	"""An Outward Payment Request on a Purchase Invoice of the Accounts user's own company."""
	if not can_release():
		frappe.throw(_("Only Accounts Managers can handle payment requests."), frappe.PermissionError)
	from a3_sola.api.dealer_tasks import session_company

	pr = frappe.get_doc("Payment Request", name)
	if pr.payment_request_type != "Outward" or pr.reference_doctype != "Purchase Invoice" or pr.company != session_company():
		frappe.throw(_("That payment request is not yours to handle."), frappe.PermissionError)
	return pr


def payment_requests():
	"""The company's dealer payment requests, newest first: where each stands and what is left to pay."""
	from a3_sola.api.dealer_tasks import session_company

	if not can_release():
		frappe.throw(_("Only Accounts Managers can handle payment requests."), frappe.PermissionError)
	out = []
	for r in frappe.get_all("Payment Request", filters={"payment_request_type": "Outward", "reference_doctype": "Purchase Invoice",
			"company": session_company(), "docstatus": ["<", 2]}, fields=["name", "party", "reference_name", "grand_total", "docstatus", "status", "creation"],
			order_by="creation desc", limit=100):
		due = flt(frappe.db.get_value("Purchase Invoice", r.reference_name, "outstanding_amount"))
		stage = "Waiting" if r.docstatus == 0 else "Paid" if r.status == "Paid" or due <= 0.005 else "Approved"
		out.append({**r, "party_name": frappe.db.get_value("Supplier", r.party, "supplier_name") or r.party, "due": due, "stage": stage,
			"label": {"Waiting": _("Waiting for approval"), "Approved": _("Approved, to be paid"), "Paid": _("Paid")}[stage],
			"tone": {"Waiting": "quotation", "Approved": "interested", "Paid": "converted"}[stage]})
	return out


@frappe.whitelist(methods=["POST"])
def approve_request(name):
	"""Approve a dealer's payment request: submit it."""
	pr = _request(name)
	if pr.docstatus != 0:
		frappe.throw(_("This request is already approved."))
	pr.submit()
	return {"name": pr.name}


@frappe.whitelist(methods=["POST"])
def reject_request(name):
	"""Turn a waiting request down: it is deleted and the dealer can ask again."""
	pr = _request(name)
	if pr.docstatus != 0:
		frappe.throw(_("Only a request still waiting for approval can be turned down."))
	frappe.delete_doc("Payment Request", pr.name)
	return {"name": name}


@frappe.whitelist(methods=["POST"])
def pay_request(name, reference_no, reference_date=None):
	"""Pay an approved request: a Payment Entry for what is still open on its invoice."""
	pr = _request(name)
	if not (reference_no or "").strip():
		frappe.throw(_("Enter the payment's reference number (cheque, UTR or receipt)."))
	if pr.docstatus != 1 or pr.status == "Paid" or flt(frappe.db.get_value("Purchase Invoice", pr.reference_name, "outstanding_amount")) <= 0.005:
		frappe.throw(_("Nothing is waiting to be paid on this request."))
	return {"payment_entry": _pay(("Purchase Invoice", pr.reference_name), reference_no, reference_date)}


def _tds_ready(category, company):
	return bool(category and frappe.db.exists("Tax Withholding Account", {"parent": category, "company": company}))


@frappe.whitelist(methods=["POST"])
def release_commission(invoice):
	"""Release a paid sale's commission: make and submit the dealer's Purchase Invoice, which
	clears the accrual into what the company owes the dealer (TDS withheld where configured)."""
	if not can_release():
		frappe.throw(_("Only Accounts Managers can release a commission."), frappe.PermissionError)
	si = frappe.get_doc("Sales Invoice", invoice)
	si.check_permission("write")
	sync_invoice(si.name)
	si.reload()
	if si.a3s_commission_status != "Releasable":
		frappe.throw(_("The commission can be released once the customer has paid this invoice in full (status now: {0}).")
			.format(si.a3s_commission_status or _("none")), title=_("Not Releasable Yet"))
	supplier = frappe.db.get_value("Sales Partner", si.sales_partner, "a3s_supplier")
	if not supplier:
		frappe.throw(_("{0} has no Supplier to pay: save the dealer on the Users page first.").format(si.sales_partner))
	expense, accrued = accounts(si.company)
	abbr = frappe.get_cached_value("Company", si.company, "abbr")
	item = next((n for n in (f"Dealer Commission - {abbr}", "Dealer Commission") if frappe.db.exists("Item", n)), None)
	if not item:
		frappe.throw(_("The Dealer Commission item is missing."))
	category = frappe.db.get_value("Supplier", supplier, "tax_withholding_category")
	pi = frappe.get_doc({"doctype": "Purchase Invoice", "company": si.company, "supplier": supplier,
		"posting_date": frappe.utils.today(), "set_posting_time": 1, "bill_no": si.name, "bill_date": si.posting_date,
		"remarks": _("Dealer commission on {0}").format(si.name),
		"items": [{"item_code": item, "qty": 1, "rate": si.a3s_commission_amount, "expense_account": accrued,
			"cost_center": frappe.get_cached_value("Company", si.company, "cost_center"), "a3s_commission_si": si.name}]})
	if _tds_ready(category, si.company):
		pi.apply_tds, pi.tax_withholding_category = 1, category
	pi.set_missing_values()
	pi.insert(ignore_permissions=True)
	pi.submit()
	si.db_set({"a3s_commission_pi": pi.name, "a3s_commission_status": "Released"}, update_modified=False)
	notify_dealer(si.name, "Released")
	return {"purchase_invoice": pi.name, "tds_applied": bool(pi.apply_tds)}


MESSAGE = {"Released": _("Your commission of {amount} on {customer}'s sale is now invoiced and will be paid to you."),
	"Paid": _("Your commission of {amount} on {customer}'s sale has been paid.")}


def notify_dealer(invoice, status):
	"""E-mail the dealer when his commission is released and when it is paid. Never stops the
	accounting: no outgoing mailbox, or a failed send, is only logged."""
	try:
		from a3_sola.api.portal_share import _outgoing_account

		si = frappe.db.get_value("Sales Invoice", invoice, ["sales_partner", "customer", "a3s_commission_amount"], as_dict=True)
		user = si and frappe.db.get_value("Sales Partner", si.sales_partner, "a3s_user")
		if not user or status not in MESSAGE or not _outgoing_account("User"):
			return
		text = MESSAGE[status].format(amount=frappe.utils.fmt_money(si.a3s_commission_amount, currency="INR"),
			customer=frappe.db.get_value("Customer", si.customer, "customer_name") or si.customer)
		frappe.sendmail(recipients=[user], subject=_("Commission {0}").format(_(status).lower()),
			message="<p>{0}</p><p><a href=\"{1}\">{2}</a></p>".format(text, frappe.utils.get_url("/a3solaportal/dealer-commission"), _("See your commission")))
	except Exception:
		frappe.log_error(title="Dealer commission e-mail")
