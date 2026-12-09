# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Settings defaults that name a company's own master, read for the company at hand.

A3 Sola Settings is one record for the site. The tariff, the statutory fee schedule and the
subsidy scheme it names are shared by every company now (patches/v1_3/shared_regulatory_masters),
so for them the settings' record is every company's and is returned as it is. The warehouses
are still each one company's.

Where the doctype still carries a company, a default is read for a company: the record the
settings name where it is that company's (or no company's), otherwise that company's own
record of the same name. A company without one gets None rather than another company's.
"""

import frappe

#: Settings field: (doctype, title field). Swapped on save as well (localise_defaults).
COMPANY_DEFAULTS = {
	"default_tariff": ("Electricity Tariff", "tariff_name"),
	"default_fee_schedule": ("Statutory Fee Schedule", "schedule_name"),
	"default_subsidy_scheme": ("Subsidy Scheme", "scheme_name"),
}
#: Read for a company only: a warehouse is chosen in code, never stamped on a new record.
READ_ONLY_DEFAULTS = {
	"default_source_warehouse": ("Warehouse", "warehouse_name"),
	"site_warehouse_group": ("Warehouse", "warehouse_name"),
}
TITLE_FIELDS = {d: t for d, t in (*COMPANY_DEFAULTS.values(), *READ_ONLY_DEFAULTS.values())}


def home_company():
	"""The site's own company - the one A3 Sola Settings' free text (outreach signature,
	website, social links, the RIM letterhead) was written for."""
	return frappe.defaults.get_global_default("company")


def current_company():
	"""The user's company: his default where he is permitted on it, else the first he is
	permitted on, else (staff on every company) the site's default company."""
	from a3_sola.api.permissions import get_permitted_companies

	default = frappe.defaults.get_user_default("Company")
	permitted = get_permitted_companies()
	if permitted is None:
		return default or frappe.defaults.get_global_default("company")
	if default in permitted:
		return default
	return permitted[0] if permitted else None


def for_company(doctype, name, company):
	"""`name`, or the record of the same title in `company` where `name` is another company's."""
	if not name or not company:
		return name
	if not frappe.get_meta(doctype).has_field("company"):
		# Shared by every company: the one record is everyone's.
		return name
	title_field = TITLE_FIELDS.get(doctype)
	row = frappe.db.get_value(doctype, name, ["company", title_field], as_dict=True) if title_field else None
	if not row or not row.company or row.company == company:
		return name
	filters = {title_field: row.get(title_field), "company": company}
	if frappe.get_meta(doctype).has_field("is_active"):
		return frappe.db.get_value(doctype, {**filters, "is_active": 1}, "name") or frappe.db.get_value(
			doctype, filters, "name")
	return frappe.db.get_value(doctype, filters, "name")


def company_default(fieldname, company=None):
	"""The settings default `fieldname`, as `company`'s own record (the user's company if none given)."""
	from a3_sola.api.settings import get_value

	value = get_value(fieldname)
	doctype, _title = COMPANY_DEFAULTS.get(fieldname) or READ_ONLY_DEFAULTS[fieldname]
	if not value or not frappe.db.exists(doctype, value):
		return None
	return for_company(doctype, value, company or current_company())


def localise_defaults(doc, method=None):
	"""`before_validate` on every doctype: a record carrying a site default that is another
	company's - the subsidy scheme Frappe puts on every new record, say - takes its own
	company's record of the same name instead. Only the site defaults are swapped: any other
	record from another company is left, for the cross-company check to refuse."""
	company = doc.get("company")
	if not company or doc.meta.issingle or doc.meta.istable:
		return
	# The record itself and its rows (an estimate's sizing options carry a scheme too).
	records = [doc] + [row for df in doc.meta.get_table_fields() for row in (doc.get(df.fieldname) or [])]
	if not any(_default_fields(d.meta) for d in records):
		return
	from a3_sola.api.settings import get_value

	defaults = {get_value(f) for f in COMPANY_DEFAULTS} - {None, ""}
	for record in records:
		for df in _default_fields(record.meta):
			value = record.get(df.fieldname)
			if value and value in defaults:
				own = for_company(df.options, value, company)
				if own != value:
					record.set(df.fieldname, own)


def _default_fields(meta):
	targets = {d for d, _t in COMPANY_DEFAULTS.values()}
	return [df for df in meta.get_link_fields() if df.options in targets]
