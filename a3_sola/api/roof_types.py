# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Roof Types (www/a3solaportal/roof-types): the company's own roof types, each
with what its mounting structure and installation cost per kW - the estimate's Mounting and
Installation lines (api/expenses) - and its structure BOMs by panel capacity, the BOM a project
on that roof is built from (api/structure_bom). Admins only, and only their own company's.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from a3_sola.api import catalogue
from a3_sola.api.portal_users import require_admin

DOCTYPE = "Roof Type"
#: The roof's own fields the page edits, as typed.
FIELDS = ("roof_type", "area_per_kw_sqft", "typical_tilt_degrees", "mounting_structure_specification",
	"mounting_structure_make", "mounting_structure_rate_per_kw", "installation_specification",
	"installation_rate_per_kw", "notes")
NUMBERS = {"area_per_kw_sqft", "typical_tilt_degrees", "mounting_structure_rate_per_kw", "installation_rate_per_kw"}


def _company():
	require_admin()
	# As the top bar names it: the user's company, else their default, else the site's.
	company = catalogue.user_company() or frappe.defaults.get_user_default("Company") \
		or frappe.defaults.get_global_default("company")
	if not company:
		frappe.throw(_("Your login has no company."), frappe.PermissionError)
	return company


def _bom_choices(company):
	"""The submitted, active BOMs the company may use, newest first, labelled by the Item they make."""
	boms = frappe.get_all("BOM", filters={"docstatus": 1, "is_active": 1}, fields=["name", "item", "item_name", "company"],
		order_by="modified desc", limit_page_length=0)
	return [{"value": b.name, "label": "{0} · {1}".format(b.item_name or b.item, b.name)}
		for b in boms if catalogue.bom_usable(b.company, company)]


def _usage(company):
	"""How many customers, estimates and projects are on each of the company's roof types."""
	out = {}
	for doctype in ("Solar Consumer", "Solar Design Estimate", "Solar Installation"):
		if not frappe.get_meta(doctype).has_field("roof_type"):
			continue
		filters = {"roof_type": ["is", "set"]}
		if frappe.get_meta(doctype).has_field("company"):
			filters["company"] = company
		for r in frappe.get_all(doctype, filters=filters, fields=["roof_type", "count(name) as n"], group_by="roof_type"):
			out[r.roof_type] = out.get(r.roof_type, 0) + cint(r.n)
	return out


@frappe.whitelist()
def data():
	"""The company's roof types with their structure BOMs, and the choices the page offers."""
	company = _company()
	used = _usage(company)
	roofs = []
	for r in frappe.get_all(DOCTYPE, filters={"company": company}, fields=["name", *FIELDS], order_by="roof_type asc"):
		rows = frappe.get_all("Roof Type Structure BOM", filters={"parenttype": DOCTYPE, "parent": r.name},
			fields=["panel_capacity_kw", "bom", "remarks"], order_by="panel_capacity_kw asc")
		roofs.append({**r, "structure_boms": rows, "used": used.get(r.name, 0)})
	makes = frappe.get_all("Component Make", filters={"company": company, "component_type": "Mounting Structure"},
		fields=["name", "make_name"], order_by="make_name asc")
	return {
		"roofs": roofs,
		"boms": _bom_choices(company),
		"makes": [{"value": m.name, "label": m.make_name or m.name} for m in makes],
	}


@frappe.whitelist(methods=["POST"])
def save(roof):
	"""Add a roof type, or change one of the company's: its fields and its whole Structure BOMs table."""
	company = _company()
	roof = frappe.parse_json(roof) if isinstance(roof, str) else (roof or {})
	name = (roof.get("name") or "").strip()
	if name:
		if frappe.db.get_value(DOCTYPE, name, "company") != company:
			frappe.throw(_("Roof type {0} is not your company's.").format(name), frappe.PermissionError)
		doc = frappe.get_doc(DOCTYPE, name)
	else:
		doc = frappe.new_doc(DOCTYPE)
		doc.company = company
	for field in FIELDS:
		if field not in roof:
			continue
		value = roof.get(field)
		doc.set(field, flt(value) if field in NUMBERS else ((str(value).strip() or None) if value is not None else None))
	if not (doc.roof_type or "").strip():
		frappe.throw(_("Give the roof type a name."), title=_("Missing Name"))
	if doc.mounting_structure_make and frappe.db.get_value("Component Make", doc.mounting_structure_make, "company") not in (company, None):
		frappe.throw(_("That make is not your company's."), frappe.PermissionError)
	if "structure_boms" in roof:
		doc.set("structure_boms", [])
		for row in roof.get("structure_boms") or []:
			if not isinstance(row, dict) or not (row.get("bom") or flt(row.get("panel_capacity_kw"))):
				continue
			doc.append("structure_boms", {"panel_capacity_kw": flt(row.get("panel_capacity_kw")),
				"bom": (row.get("bom") or "").strip() or None, "remarks": (row.get("remarks") or "").strip() or None})
	doc.save(ignore_permissions=True)
	return {"name": doc.name, "data": data()}


@frappe.whitelist(methods=["POST"])
def delete(name):
	"""Remove one of the company's roof types that no customer, estimate or project is on."""
	company = _company()
	if frappe.db.get_value(DOCTYPE, name, "company") != company:
		frappe.throw(_("Roof type {0} is not your company's.").format(name), frappe.PermissionError)
	if _usage(company).get(name):
		frappe.throw(_("Customers, estimates or projects are on this roof type, so it stays."), title=_("In Use"))
	frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)
	return data()
