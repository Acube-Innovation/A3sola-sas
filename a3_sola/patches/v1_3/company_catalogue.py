# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Every tenant company gets its own product catalogue and selling price list (api/catalogue).

ERPNext shares Items, bundles and Item Prices across companies, so a tenant saw the first
company's catalogue and prices. From here a tenant sees only the Items in its own catalogue
and prices in "<Company> Selling". What it already uses - in its packages and its sales and
purchase documents - is put in its catalogue so nothing it has goes missing. Its packages
with no price are put back to Draft, and its admin is asked the catalogue setup questions on
next sign-in. The first company is untouched: it keeps every Item and Standard Selling.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api import catalogue
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS
from a3_sola.setup.install import default_company

FIELDS = (catalogue.OWN, catalogue.PRICE_LIST, catalogue.SETUP)
#: The rows whose Items a company already uses: (child doctype, its parent doctype).
USED_IN = (
	("Quotation Item", "Quotation"), ("Sales Order Item", "Sales Order"), ("Sales Invoice Item", "Sales Invoice"),
	("Delivery Note Item", "Delivery Note"), ("Purchase Order Item", "Purchase Order"),
	("Purchase Invoice Item", "Purchase Invoice"), ("Material Request Item", "Material Request"),
)


def execute():
	create_custom_fields({"Company": [f for f in PLATFORM_CUSTOM_FIELDS["Company"] if f["fieldname"] in FIELDS]},
		ignore_validate=True)
	frappe.clear_cache(doctype="Company")
	first = default_company()
	for company in frappe.get_all("Tenant", filters={"company": ["is", "set"]}, pluck="company"):
		if company == first or not frappe.db.exists("Company", company):
			continue
		catalogue.start(company)
		catalogue.adopt(company, _used(company), "Ready-made")
		_package_items(company)
		for name in frappe.get_all("Solar Package", filters={"company": company, "status": "Active",
				"name": ["not in", _priced(company)]}, pluck="name"):
			frappe.db.set_value("Solar Package", name, "status", "Draft", update_modified=False)


def _used(company):
	items = set()
	for child, parent in USED_IN:
		if not frappe.db.exists("DocType", child):
			continue
		items |= set(frappe.db.sql_list(
			"select distinct c.item_code from `tab{0}` c join `tab{1}` p on p.name = c.parent "
			"where p.company = %s and c.item_code is not null".format(child, parent), company))
	return items


def _package_items(company):
	from a3_sola.api.package_kits import TABLES

	for name in frappe.get_all("Solar Package", filters={"company": company}, pluck="name"):
		doc = frappe.get_doc("Solar Package", name)
		if doc.get("item"):
			catalogue.adopt(company, [doc.item], "Package")
		items = []
		for table, spec in TABLES.items():
			items += [row.get(spec["item"]) for row in doc.get(table) or []]
		catalogue.adopt(company, items, "Ready-made")


def _priced(company):
	return frappe.get_all("Solar Package Pricing Option", filters={"parenttype": "Solar Package"}, pluck="parent",
		distinct=True) or [""]
