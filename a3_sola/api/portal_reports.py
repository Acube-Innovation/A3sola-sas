# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Portal pages for three of ERPNext's own reports - receivables ageing, trial balance, stock balance -
and two ledgers (api/portal_ledgers): a customer's account and a project's income and expenses.

Not an endpoint: each page runs the report on the server as the signed-in user, for their
company, and draws the rows. `frappe.desk.query_report.run` does the permission check, so a
user the report refuses sees the portal's refusal page, never another company's figures.
"""

import frappe
from frappe import _
from frappe.utils import add_days, fmt_money, format_date, getdate, today

#: slug -> the ERPNext report, the doctype a user must be able to read, the columns shown (the
#: report's others - party account, cost centre, contact - are noise on a portal page) and the
#: date filters it takes.
REPORTS = {
	"receivables": {
		"title": "Receivables Ageing", "subtitle": "Who owes us, by how long", "icon": "wallet",
		"report": "Accounts Receivable", "doctype": "Sales Invoice", "dates": ("report_date",),
		"show": ("posting_date", "party", "voucher_no", "due_date", "invoiced", "paid", "outstanding",
			"age", "range1", "range2", "range3", "range4", "range5"),
	},
	"trial-balance": {
		"title": "Trial Balance", "subtitle": "Debit and credit by account", "icon": "ledger",
		"report": "Trial Balance", "doctype": "GL Entry", "dates": ("from_date", "to_date"),
		"show": ("account", "opening_debit", "opening_credit", "debit", "credit", "closing_debit", "closing_credit"),
	},
	"stock-balance": {
		"title": "Stock Balance", "subtitle": "Quantity and value in each store", "icon": "inbox",
		"report": "Stock Balance", "doctype": "Stock Ledger Entry", "dates": ("from_date", "to_date"),
		"show": ("item_name", "warehouse", "opening_qty", "in_qty", "out_qty", "bal_qty", "val_rate", "bal_val"),
	},
	"customer-ledger": {"title": "Customer Ledger", "subtitle": "One customer's bills and payments", "icon": "ledger",
		"doctype": "GL Entry", "ledger": "customer", "pick": "Customer", "dates": ("from_date", "to_date")},
	"project-ledger": {"title": "Project Ledger", "subtitle": "A project's income, expenses and profit", "icon": "briefcase",
		"doctype": "GL Entry", "ledger": "project", "pick": "Project", "dates": ()},
}
BASE = "/a3solaportal/reports/"


def route_doctypes():
	"""route -> doctype, for the menu: a user who cannot read it is not offered the report."""
	return {BASE + slug: cfg["doctype"] for slug, cfg in REPORTS.items()}


def _date(name, default):
	try:
		return getdate(frappe.form_dict.get(name) or default)
	except Exception:
		return getdate(default)


def _filters(slug, company):
	from erpnext.accounts.utils import get_fiscal_year

	if slug == "receivables":
		on = _date("report_date", today())
		return {"report_date": on, "ageing_based_on": "Due Date", "range": "30, 60, 90, 120",
			"range1": 30, "range2": 60, "range3": 90, "range4": 120}, {"report_date": str(on)}
	end = _date("to_date", today())
	fy = get_fiscal_year(end, company=company)
	start = _date("from_date", fy[1])
	shown = {"from_date": str(start), "to_date": str(end)}
	if slug == "stock-balance":
		return {"from_date": start, "to_date": end}, shown
	return {"fiscal_year": fy[0], "from_date": start, "to_date": end, "show_zero_values": 0,
		"with_period_closing_entry_for_opening": 1, "with_period_closing_entry_for_current_period": 1,
		"show_unclosed_fy_pl_balances": 0, "show_net_values": 1}, shown


def _ledger(row, col):
	"""A Trial Balance account opens the ledger lines posted to it; a group or the total holds none."""
	if col["fieldname"] == "account" and row.get("account") and not row.get("is_group_account") and frappe.db.exists("Account", row["account"]):
		return "/a3solaportal/gl-entries?account=" + frappe.utils.quote(row["account"])
	return None


def _cell(col, value, currency, route=None):
	kind = col.get("fieldtype")
	if value in (None, ""):
		return {"text": "", "num": kind in ("Currency", "Float", "Int")}
	if kind == "Currency":
		return {"text": fmt_money(value, currency=currency), "num": True}
	if kind == "Float":
		return {"text": f"{float(value):,.2f}".rstrip("0").rstrip("."), "num": True}
	if kind == "Int":
		return {"text": str(int(value)), "num": True}
	if kind == "Date":
		return {"text": format_date(value, "d MMM yyyy"), "num": False}
	return {"text": str(value), "num": False, "route": route}


def report_context(context, slug):
	from a3_sola.api.company_people import company_of_session
	from a3_sola.api.partner_scope import is_partner
	from a3_sola.www.a3solaportal import fill_shell, require_login

	require_login(BASE + slug)
	cfg = REPORTS[slug]
	if is_partner() or not frappe.has_permission(cfg["doctype"], "read"):
		raise frappe.PermissionError(_("You cannot open this report."))
	company = company_of_session() or frappe.defaults.get_global_default("company")
	fill_shell(context, active_route=BASE + slug, page_title=cfg["title"],
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": cfg["title"]}])
	context.report = {**cfg, "slug": slug, "company": company, "route": BASE + slug}
	if cfg.get("ledger"):
		from a3_sola.api import portal_ledgers

		build = portal_ledgers.customer if cfg["ledger"] == "customer" else portal_ledgers.project
		currency = frappe.get_cached_value("Company", company, "default_currency")
		context.update(build(company, currency, frappe.form_dict.get("pick") or "", _date, _cell))
		return context
	filters, shown = _filters(slug, company)
	from frappe.desk.query_report import run

	data = run(cfg["report"], filters=frappe._dict(filters | {"company": company}), ignore_prepared_report=True)
	cols = {c.get("fieldname"): c for c in data.get("columns") or [] if isinstance(c, dict)}
	cols = [cols[f] for f in cfg["show"] if f in cols]
	currency = frappe.get_cached_value("Company", company, "default_currency")
	rows = []
	for r in data.get("result") or []:
		if not isinstance(r, dict) or not any(r.get(c["fieldname"]) not in (None, "") for c in cols):
			continue
		# A group line (Trial Balance's parents, the Total line) is drawn the way the report marks it.
		rows.append({"cells": [_cell(c, r.get(c["fieldname"]), currency, _ledger(r, c)) for c in cols], "total": (r.get("account") or r.get("party") or r.get("item_code") or "Total").strip("'") == "Total"})
	context.headers = [{"label": _(c.get("label") or c["fieldname"]), "num": c.get("fieldtype") in ("Currency", "Float", "Int")} for c in cols]
	context.rows = rows
	context.shown = shown
	return context
