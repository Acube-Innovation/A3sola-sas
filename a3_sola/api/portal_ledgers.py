# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Customer Ledger and Project Ledger pages (api/portal_reports, which checks that the user
may read GL Entry and gives the company). Nothing is saved."""

import frappe
from frappe import _
from frappe.utils import flt, fmt_money, getdate, today

from a3_sola.api import costing


def _head(label, num=False):
	return {"label": label, "num": num}


def _columns(spec):
	return [{"fieldname": f, "label": label, "fieldtype": kind} for f, label, kind in spec]


def _rows(columns, values, currency, cell):
	return [{"cells": [cell(c, v.get(c["fieldname"]), currency, v.get("route") if c.get("fieldname") == "voucher" else None)
		for c in columns], "total": v.get("total")} for v in values]


def _page(columns, values, currency, cell, options, picked, shown=None, summary=None, note=None):
	return {"headers": [_head(c["label"], c["fieldtype"] == "Currency") for c in columns],
		"rows": _rows(columns, values, currency, cell), "options": options, "picked": picked,
		"shown": shown or {}, "summary": summary or [], "note": note}


def _voucher_route(doctype, name):
	from a3_sola.www.a3solaportal.collections import COLLECTIONS, record_route

	slug = next((s for s, c in COLLECTIONS.items() if c.get("doctype") == doctype), None)
	return record_route(slug, name) if slug else None


# ------------------------------------------------------------------ the customer
def customer(company, currency, picked, date, cell):
	"""What the books hold against one customer: opening balance, each voucher, the balance."""
	base = {"company": company, "party_type": "Customer", "is_cancelled": 0}
	parties = frappe.get_all("GL Entry", filters=base, pluck="party", distinct=True)
	options = sorted(({"value": p, "label": frappe.db.get_value("Customer", p, "customer_name") or p} for p in parties),
		key=lambda o: o["label"].lower())
	start = date("from_date", "2000-01-01")
	end = date("to_date", today())
	shown = {"from_date": str(start), "to_date": str(end)}
	columns = _columns((("date", _("Date"), "Date"), ("type", _("Type"), "Data"), ("voucher", _("Voucher"), "Data"),
		("debit", _("Billed (Dr)"), "Currency"), ("credit", _("Received (Cr)"), "Currency"), ("balance", _("Balance"), "Currency")))
	if picked not in parties:
		return _page(columns, [], currency, cell, options, "", shown)
	entries = frappe.get_all("GL Entry", filters=dict(base, party=picked, posting_date=["<=", end]),
		fields=["posting_date", "voucher_type", "voucher_no", "debit", "credit"],
		order_by="posting_date asc, creation asc", limit_page_length=0)
	opening = flt(sum(flt(e.debit) - flt(e.credit) for e in entries if e.posting_date < getdate(start)), 2)
	balance, values = opening, []
	if opening:
		values.append({"voucher": _("Opening balance"), "balance": opening, "total": True})
	billed = received = 0.0
	for e in entries:
		if e.posting_date < getdate(start):
			continue
		balance = flt(balance + flt(e.debit) - flt(e.credit), 2)
		billed += flt(e.debit)
		received += flt(e.credit)
		values.append({"date": e.posting_date, "type": e.voucher_type, "voucher": e.voucher_no, "debit": e.debit,
			"credit": e.credit, "balance": balance, "route": _voucher_route(e.voucher_type, e.voucher_no)})
	summary = [(_("Billed"), fmt_money(billed, currency=currency)), (_("Received"), fmt_money(received, currency=currency)),
		(_("Balance due") if balance >= 0 else _("Advance held"), fmt_money(abs(balance), currency=currency))]
	return _page(columns, values, currency, cell, options, picked, shown, summary)


# ------------------------------------------------------------------ the project
def project_lines(inst):
	"""(income, expenses, statutory fees passed through) of one job, without GST on either side.

	Expenses are the project's own costing (api/costing), read and not saved, and the staff's
	approved claims that no supplier bill already carries."""
	job = frappe._dict(name=inst.project or "-", company=inst.company, solar_installation=inst.name)
	plans = frappe.get_all("Solar Billing Plan", filters={"solar_installation": inst.name}, pluck="name")
	either = [["project", "=", job.name]] + ([["solar_billing_plan", "in", plans]] if plans else [])
	invoices = frappe.get_all("Sales Invoice", filters={"company": inst.company, "docstatus": 1}, or_filters=either,
		fields=["name", "posting_date", "base_net_total", "is_statutory_reimbursement"])
	income = [costing._entry(_("Income"), "Sales Invoice", i.name, i.posting_date, i.base_net_total)
		for i in invoices if not i.is_statutory_reimbursement]
	expenses = []
	for source in (costing._material_cost, costing._labour_cost, costing._contractor_crew_cost,
			costing._subcontractor_cost, costing._expense_cost, costing._rework_cost, costing._om_cost):
		expenses += source(job)
	claims = frappe.get_all("Expense Reimbursement", filters={"solar_installation": inst.name,
		"status": ["in", ["Approved", "Paid"]]}, fields=["name", "expense_date", "amount", "description", "source_doctype"])
	expenses += [costing._entry(_("Reimbursement"), "Expense Reimbursement", c.name, c.expense_date, c.amount, c.description)
		for c in claims if c.source_doctype not in ("Purchase Invoice", "Statutory Fee Payment")]
	return income, expenses, costing._statutory_pass_through(job)


def project(company, currency, picked, date, cell):
	"""One project's income and expenses, line by line, and what is left."""
	jobs = frappe.get_all("Solar Installation", filters={"company": company, "docstatus": ["<", 2]},
		fields=["name", "consumer_name", "project", "company"], order_by="creation desc", limit_page_length=0)
	options = [{"value": j.name, "label": "{0} - {1}".format(j.name, j.consumer_name or "")} for j in jobs]
	columns = _columns((("date", _("Date"), "Date"), ("type", _("Head"), "Data"), ("voucher", _("Document"), "Data"),
		("income", _("Income"), "Currency"), ("expense", _("Expense"), "Currency")))
	inst = next((j for j in jobs if j.name == picked), None)
	if not inst:
		return _page(columns, [], currency, cell, options, "")
	income, expenses, statutory = project_lines(inst)
	values = [{"date": e["posting_date"], "type": e["cost_category"], "voucher": e["source_document"],
		"income" if e["source_doctype"] == "Sales Invoice" else "expense": e["amount"],
		"route": _voucher_route(e["source_doctype"], e["source_document"])}
		for e in sorted(income + expenses, key=lambda e: str(e["posting_date"]))]
	earned = flt(sum(e["amount"] for e in income), 2)
	spent = flt(sum(e["amount"] for e in expenses), 2)
	profit = flt(earned - spent, 2)
	if values:
		values.append({"voucher": _("Total"), "income": earned, "expense": spent, "total": True})
	summary = [(_("Income"), fmt_money(earned, currency=currency)), (_("Expenses"), fmt_money(spent, currency=currency)),
		(_("Profit") if profit >= 0 else _("Loss"), fmt_money(abs(profit), currency=currency)),
		(_("Margin"), "{0}%".format(flt(profit * 100 / earned, 1)) if earned else "-")]
	note = _("Income is what has been invoiced. Amounts are without GST.")
	if statutory:
		note += " " + _("Statutory fees of {0} paid for the customer are recovered from them and left out.").format(
			fmt_money(statutory, currency=currency))
	return _page(columns, values, currency, cell, options, picked, summary=summary, note=note)
