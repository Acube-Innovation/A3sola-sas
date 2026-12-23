# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Dealer Commission Register: what each dealer's sales have earned, and where it stands.

One row per invoice of a dealer's sale; an order not yet invoiced shows as one row of its own, with
the commission expected. Status follows the commission from Pending to Paid (api/dealers).
"""

import frappe
from frappe import _

from a3_sola.api.permissions import resolve_report_company


def execute(filters=None):
	filters = frappe._dict(filters or {})
	filters.company = resolve_report_company(filters.company)
	return columns(), data(filters)


def columns():
	return [
		{"label": _("Dealer"), "fieldname": "dealer", "fieldtype": "Link", "options": "Sales Partner", "width": 170},
		{"label": _("Customer"), "fieldname": "customer", "fieldtype": "Link", "options": "Customer", "width": 160},
		{"label": _("Sales Order"), "fieldname": "sales_order", "fieldtype": "Link", "options": "Sales Order", "width": 130},
		{"label": _("Sales Invoice"), "fieldname": "sales_invoice", "fieldtype": "Link", "options": "Sales Invoice", "width": 140},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("Invoice Total"), "fieldname": "grand_total", "fieldtype": "Currency", "width": 120},
		{"label": _("Commission"), "fieldname": "commission", "fieldtype": "Currency", "width": 120},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Commission Invoice"), "fieldname": "purchase_invoice", "fieldtype": "Link", "options": "Purchase Invoice", "width": 150},
	]


def data(f):
	rows = []
	cond, args = "", {"company": f.company}
	if f.dealer:
		cond += " and sales_partner = %(dealer)s"
		args["dealer"] = f.dealer
	for key, op, field in (("from_date", ">=", "%(from_date)s"), ("to_date", "<=", "%(to_date)s")):
		if f.get(key):
			cond += f" and {{date}} {op} {field}"
			args[key] = f.get(key)
	invoices = frappe.db.sql("""
		select si.sales_partner as dealer, si.customer, si.posting_date, si.name as sales_invoice, si.base_grand_total as grand_total,
			si.a3s_commission_amount as commission, ifnull(si.a3s_commission_status, '') as status, si.a3s_commission_pi as purchase_invoice,
			coalesce((select i.sales_order from `tabSales Invoice Item` i where i.parent = si.name and ifnull(i.sales_order, '') != '' limit 1),
				(select p.sales_order from `tabSolar Billing Plan` p where p.name = si.solar_billing_plan)) as sales_order
		from `tabSales Invoice` si
		where si.docstatus < 2 and ifnull(si.sales_partner, '') != '' and si.company = %(company)s {c}
		order by si.posting_date desc""".format(c=cond.replace("{date}", "si.posting_date")), args, as_dict=True)
	rows += invoices
	invoiced = {r.sales_order for r in invoices if r.sales_order}
	for so in frappe.db.sql("""
		select so.sales_partner as dealer, so.customer, so.transaction_date as posting_date, so.name as sales_order,
			so.a3s_commission_amount as commission, 'Pending' as status
		from `tabSales Order` so
		where so.docstatus = 1 and ifnull(so.sales_partner, '') != '' and so.company = %(company)s {c}
		order by so.transaction_date desc""".format(c=cond.replace("{date}", "so.transaction_date")), args, as_dict=True):
		if so.sales_order not in invoiced:
			rows.append(so)
	if f.status:
		rows = [r for r in rows if r.get("status") == f.status]
	return rows
