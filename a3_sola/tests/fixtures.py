# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Helpers shared across the Phase 1 test suite."""

import frappe
from frappe.utils import today


def default_company():
	company = frappe.defaults.get_global_default("company")
	return company or frappe.get_all("Company", pluck="name", limit=1)[0]


def name_of(doctype, title_field, value, company=None):
	"""Resolve a master by title, scoped to a company.

	Defaults to the site's own company so a second tenant created by the isolation tests
	cannot shadow the first one's masters. A master shared by every company (the tariff,
	the subsidy scheme) carries no company, and `company` is ignored for it.
	"""
	filters = {title_field: value}
	if frappe.get_meta(doctype).has_field("company"):
		filters["company"] = company or default_company()
	return frappe.db.get_value(doctype, filters, "name")


def scheme(company=None):
	return name_of("Subsidy Scheme", "scheme_name", "PM Surya Ghar: Muft Bijli Yojana", company)


def tariff(company=None):
	return name_of("Electricity Tariff", "tariff_name", "KSEB Domestic Bimonthly", company)


def discom(company=None):
	"""The shared KSEB DISCOM: one for every company, so `company` is ignored."""
	from a3_sola.api.kseb_bill import kseb_discom

	return kseb_discom()


def section(name="Athani", company=None):
	"""A section of the shared KSEB DISCOM: shared too, so `company` is ignored."""
	return frappe.db.get_value("DISCOM Section", {"section_name": name, "discom": discom()}, "name")


def package(code="3Kw 1PH", company=None):
	name = name_of("Solar Package", "specification_code", code, company)
	_priced(name)
	return name


def _priced(name):
	"""A package is saved with a Pricing Options row at least (Solar Package.require_pricing_options).
	The test site's seeded packages have none: each gets its default panel and inverter's, its margin
	what keeps the cost it has (solar_package.pricing_build_up), so its prices stay as they were."""
	if not name or frappe.db.exists("Solar Package Pricing Option", {"parent": name, "parenttype": "Solar Package"}):
		return
	from a3_sola.solar_crm.doctype.solar_package.solar_package import (
		default_inverter,
		default_module,
		inverter_name,
		panel_name,
		pricing_build_up,
	)

	doc = frappe.get_doc("Solar Package", name)
	panel, inverter = default_module(doc), default_inverter(doc)
	if not (panel_name(panel) and inverter_name(inverter)):
		return
	row = frappe.get_doc({"doctype": "Solar Package Pricing Option", "parent": name, "parenttype": "Solar Package",
		"parentfield": "pricing_options", "idx": 1, "panel": panel_name(panel), "inverter": inverter_name(inverter),
		"cost": frappe.utils.flt(doc.package_cost), "is_default": 1})
	row.margin = frappe.utils.flt(doc.package_cost) - sum(pricing_build_up(doc, row).values())
	row.db_insert()
	frappe.clear_document_cache("Solar Package", name)


def make_company(name, abbr, seed=True):
	"""A second company with its own masters, so tenant isolation is testable.

	Masters are per-company by design, so a second tenant needs its own set - which is
	exactly what Phase 6 provisioning will do for every new tenant.
	"""
	if not frappe.db.exists("Company", name):
		doc = frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": "INR",
				"country": "India",
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_permissions=True)
	if seed:
		from a3_sola.setup.install import seed_masters

		# Idempotent, and it covers modules added after the company was created.
		seed_masters(name)
	return name


def make_address(city="Ernakulam", state="Kerala"):
	doc = frappe.get_doc(
		{
			"doctype": "Address",
			"address_title": f"Site {frappe.generate_hash(length=6)}",
			"address_type": "Other",
			"address_line1": "Test House",
			"city": city,
			"state": state,
			"country": "India",
			"pincode": "683585",
		}
	)
	doc.flags.ignore_permissions = True
	return doc.insert(ignore_permissions=True).name


def make_lead(company=None, lead_name="Test Consumer"):
	doc = frappe.get_doc({"doctype": "Lead", "lead_name": lead_name, "company": company or default_company()})
	doc.flags.ignore_permissions = True
	return doc.insert(ignore_permissions=True).name


def make_consumer(company=None, **kwargs):
	"""A Solar Consumer converted from its own Lead, as the desk's Create button makes one.

	Pass `lead=None` for a consumer created without one.
	"""
	company = company or default_company()
	values = {
		"doctype": "Solar Consumer",
		"company": company,
		"consumer_name": "Test Consumer",
		"consumer_category": "Residential",
		"discom": discom(company),
		"discom_section": section(company=company),
		"consumer_number": frappe.generate_hash(length=10),
		"connection_type": "Single Phase",
		"sanctioned_load_kw": 5,
		"avg_consumption_units": 500,
		"billing_frequency": "Bimonthly",
		"approx_capacity_kw": 3,
		"loan_required": "No",
		"bank_account_holder_name": "Test Consumer",
		"bank_account_no": "028905004574",
		"bank_name": "ICICI Bank",
		"bank_ifsc_code": "ICIC0000289",
	}
	values.setdefault("installation_address", make_address())
	values.update(kwargs)
	if "lead" not in kwargs:
		values["lead"] = make_lead(company, values["consumer_name"])
	doc = frappe.get_doc(values)
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	if doc.lead:
		frappe.db.set_value("Lead", doc.lead, "solar_consumer", doc.name, update_modified=False)
	return doc


def make_survey(consumer, segments=((400, True),), shading=0, submit=True, **kwargs):
	values = {
		"doctype": "Site Survey",
		"company": consumer.company,
		"solar_consumer": consumer.name,
		"survey_date": today(),
		"roof_type": name_of("Roof Type", "roof_type", "RCC Flat", consumer.company),
		"total_roof_area_sqft": sum(a for a, _ in segments),
		"feasibility_status": "Feasible",
		"roof_segments": [
			{"segment_name": f"S{i}", "area_sqft": area, "is_usable": 1 if usable else 0}
			for i, (area, usable) in enumerate(segments, start=1)
		],
	}
	if shading:
		values["shadow_observations"] = [
			{"time_slot": "10:00", "shading_percent": shading},
			{"time_slot": "14:00", "shading_percent": shading},
		]
	values.update(kwargs)
	doc = frappe.get_doc(values)
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


def make_estimate(consumer, survey=None, with_default_options=True, submit=False, **kwargs):
	values = {
		"doctype": "Solar Design Estimate",
		"company": consumer.company,
		"solar_consumer": consumer.name,
		"site_survey": survey.name if survey else None,
		"estimate_date": today(),
		"subsidy_scheme": scheme(consumer.company),
		"electricity_tariff": tariff(consumer.company),
		"net_meter_mode": "Purchased by Customer",
	}
	if with_default_options and "options" not in kwargs:
		pkg = package("3Kw 1PH", consumer.company)
		values["options"] = [
			{
				"option_name": "Option 1 - String Inverter",
				"inverter_topology": "String",
				"solar_package": pkg,
				"system_cost": 215000,
				"is_recommended": 1,
				"display_order": 1,
			}
		]
	values.update(kwargs)
	doc = frappe.get_doc(values)
	doc.flags.ignore_permissions = True
	doc.insert(ignore_permissions=True)
	if submit:
		doc.submit()
	return doc


#: The GST fields India Compliance adds on production; a test site without that app gets
#: them here, so the sales order page's customer box is tested as production shows it.
GST_STATES = ["01-Jammu and Kashmir", "07-Delhi", "27-Maharashtra", "29-Karnataka", "32-Kerala", "33-Tamil Nadu"]
GST_CATEGORIES = "Registered Regular\nRegistered Composition\nUnregistered\nSEZ\nOverseas\nDeemed Export\nUIN Holders\nTax Deductor\nTax Collector\nInput Service Distributor"


def ensure_gst_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	wanted = {
		"Customer": [
			{"fieldname": "gstin", "label": "GSTIN / UIN", "fieldtype": "Data", "insert_after": "tax_id"},
			{"fieldname": "gst_category", "label": "GST Category", "fieldtype": "Select", "options": GST_CATEGORIES,
				"default": "Unregistered", "insert_after": "gstin"},
		],
		"Address": [
			{"fieldname": "gstin", "label": "GSTIN / UIN", "fieldtype": "Data", "insert_after": "fax"},
			{"fieldname": "gst_category", "label": "GST Category", "fieldtype": "Select", "options": GST_CATEGORIES,
				"default": "Unregistered", "insert_after": "gstin"},
		],
		"Sales Order": [
			{"fieldname": "gst_category", "label": "GST Category", "fieldtype": "Data", "read_only": 1,
				"fetch_from": "customer_address.gst_category", "insert_after": "customer_address"},
			{"fieldname": "billing_address_gstin", "label": "Billing Address GSTIN", "fieldtype": "Data", "read_only": 1,
				"fetch_from": "customer_address.gstin", "insert_after": "gst_category"},
			{"fieldname": "place_of_supply", "label": "Place of Supply", "fieldtype": "Autocomplete",
				"options": "\n".join(GST_STATES), "insert_after": "billing_address_gstin"},
		],
	}
	missing = {dt: [f for f in fields if not frappe.get_meta(dt).has_field(f["fieldname"])] for dt, fields in wanted.items()}
	missing = {dt: fields for dt, fields in missing.items() if fields}
	if missing:
		create_custom_fields(missing, ignore_validate=True)
		frappe.clear_cache()
