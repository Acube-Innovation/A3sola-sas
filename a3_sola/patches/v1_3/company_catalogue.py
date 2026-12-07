# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Every tenant company gets its own product catalogue and selling price list (api/catalogue).

ERPNext shares Items, bundles and Item Prices across companies, so a tenant saw the first
company's catalogue and prices. From here a tenant sees only the Items in its own catalogue -
copies it owns, made when its admin answers the catalogue setup questions on next sign-in -
and prices in "<Company> Selling". Its packages with no price are put back to Draft. The first company is untouched: it keeps every Item and Standard Selling.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api import catalogue
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS
from a3_sola.setup.install import default_company

FIELDS = (catalogue.OWN, catalogue.PRICE_LIST, catalogue.SETUP)
GLOBAL_DOCTYPES = ("Item", "Product Bundle", "BOM", "Solar Package")


def execute():
	create_custom_fields({"Company": [f for f in PLATFORM_CUSTOM_FIELDS["Company"] if f["fieldname"] in FIELDS],
		# The Global tick: what new clients may copy, chosen by the platform team in the desk.
		**{dt: PLATFORM_CUSTOM_FIELDS[dt] for dt in GLOBAL_DOCTYPES}}, ignore_validate=True)
	for doctype in ("Company",) + GLOBAL_DOCTYPES:
		frappe.clear_cache(doctype=doctype)
	first = default_company()
	for company in frappe.get_all("Tenant", filters={"company": ["is", "set"]}, pluck="company"):
		if company == first or not frappe.db.exists("Company", company):
			continue
		catalogue.start(company)
		# A package's own Item is the company's; nothing of another company's is taken in.
		for item in frappe.get_all("Solar Package", filters={"company": company, "item": ["is", "set"]}, pluck="item"):
			catalogue.adopt(company, [item], "Package")
		for name in frappe.get_all("Solar Package", filters={"company": company, "status": "Active",
				"name": ["not in", _priced(company)]}, pluck="name"):
			frappe.db.set_value("Solar Package", name, "status", "Draft", update_modified=False)


def _priced(company):
	return frappe.get_all("Solar Package Pricing Option", filters={"parenttype": "Solar Package"}, pluck="parent",
		distinct=True) or [""]
