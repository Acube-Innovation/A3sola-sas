# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Delete a package, an Item, a bundle or a BOM from the portal, or see what still uses it.

A record that other records name cannot be deleted. Instead of a bare refusal, the page asks
`connections` for those records: each with its portal page where it has one, so the admin can
open it, take the package, Item, bundle or BOM off it (or delete it), and then delete. The
list is Frappe's own link check (frappe.model.delete_doc), so what it shows is exactly what
blocks the delete. Records the delete clears by itself are left out: an Item's prices and
stock bins, and its variants, which go with it; and the Item's place in the user's own
company's catalogue (Company Item), which is removed with it. Another company's catalogue
still listing the Item does block it, as that company uses it.

Admins only, and only their own company's records (portal_packages._own, catalogue.check_*).
Every delete goes to Deleted Documents, where it can be restored.
"""

import frappe
from frappe import _
from frappe.model.delete_doc import get_dynamic_linked_docs, get_linked_docs

from a3_sola.api import catalogue
from a3_sola.api.portal_users import require_admin

KINDS = {"package": "Solar Package", "item": "Item", "bundle": "Product Bundle", "bom": "BOM"}
#: What a record's own delete removes with it (its on_trash), so they never block it.
CLEARED = {"Item": {"Bin", "Item Price", "Item"}}
#: How a linked record is named on the page, where the doctype says it badly.
LABELS = {"Solar Installation": "Project", "Solar Consumer": "Customer", "Solar Package": "Package",
	"Product Bundle": "Bundle", "Installation Stage Template": "Task template",
	"Company Item": "Another company's catalogue"}
#: The catalogue's own pages: an edit form taking ?name=.
EDIT_PAGES = {"Solar Package": "packages", "Item": "items", "Product Bundle": "bundles", "BOM": "boms"}
#: At most this many records are listed; the count says how many there are.
LIMIT = 100


def _doc(kind, name, ptype="read"):
	# ptype is checked for packages only: Items, bundles and BOMs go by the catalogue's checks.
	"""The record, if the user may manage it."""
	require_admin()
	doctype = KINDS.get(kind)
	if not doctype:
		frappe.throw(_("Unknown kind {0}.").format(kind))
	if not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("{0} {1} no longer exists.").format(_(LABELS.get(doctype, doctype)), name), frappe.DoesNotExistError)
	if doctype == "Solar Package":
		from a3_sola.api.portal_packages import _own

		return _own(name, ptype)
	if doctype == "Item":
		catalogue.check_item(name)
	elif doctype == "Product Bundle":
		catalogue.check_item(frappe.db.get_value("Product Bundle", name, "new_item_code"))
	else:
		catalogue.check_bom(name)
	return frappe.get_doc(doctype, name)


def _portal_routes():
	"""{doctype: slug} for every doctype with a portal page at /a3solaportal/<slug>/<name>."""
	from a3_sola.registry import merged_website_route_rules
	from a3_sola.www.a3solaportal import PARTNER_NAV
	from a3_sola.www.a3solaportal.collections import COLLECTIONS

	by_slug = {route.rsplit("/", 1)[-1]: dt for route, dt in PARTNER_NAV.items()}
	by_slug.update({slug: c.get("doctype") for slug, c in COLLECTIONS.items() if c.get("doctype")})
	viewable = {r["from_route"].split("/")[2] for r in merged_website_route_rules()
		if r.get("from_route", "").startswith("/a3solaportal/") and r["from_route"].endswith("/<name>")}
	return {dt: slug for slug, dt in by_slug.items() if slug in viewable}


def _url(doctype, name, routes):
	if doctype in EDIT_PAGES:
		return "/a3solaportal/{0}/edit?name={1}".format(EDIT_PAGES[doctype], frappe.utils.quote(name))
	if doctype in routes:
		return "/a3solaportal/{0}/{1}".format(routes[doctype], frappe.utils.quote(name))
	return ""


def _title(doctype, name):
	if doctype == "Company Item":
		return frappe.db.get_value("Company Item", name, "company") or "", ""
	meta = frappe.get_meta(doctype)
	field = meta.title_field if meta.title_field and meta.has_field(meta.title_field) else None
	fields = ["docstatus"] + ([field] if field else []) + (["status"] if meta.has_field("status") else [])
	row = frappe.db.get_value(doctype, name, fields, as_dict=True) or {}
	status = row.get("status") or (meta.is_submittable and {0: "Draft", 1: "Submitted", 2: "Cancelled"}.get(row.get("docstatus"))) or ""
	title = row.get(field) if field else ""
	return (title if title and title != name else ""), status


def _own_catalogue_rows(doc):
	"""The user's own company's Company Item rows for this Item: removed with it."""
	company = catalogue.user_company()
	if doc.doctype != "Item" or not company:
		return []
	return frappe.get_all("Company Item", filters={"item": doc.name, "company": company}, pluck="name")


def find(doc):
	"""The records that keep `doc` from being deleted: [(doctype, name)]."""
	cleared = CLEARED.get(doc.doctype, set())
	own = set(_own_catalogue_rows(doc))
	seen, out = set(), []
	for link in get_linked_docs(doc) + get_dynamic_linked_docs(doc):
		key = (link["reference_doctype"], link["reference_docname"])
		if key[0] in cleared or key in seen or key == (doc.doctype, doc.name) or (key[0] == "Company Item" and key[1] in own):
			continue
		seen.add(key)
		out.append(key)
	return out


def _describe(keys):
	routes = _portal_routes()
	rows = []
	for doctype, name in keys[:LIMIT]:
		title, status = _title(doctype, name)
		rows.append({"doctype": doctype, "label": _(LABELS.get(doctype, doctype)), "name": name, "title": title,
			"status": _(status) if status else "", "url": _url(doctype, name, routes)})
	return sorted(rows, key=lambda r: (r["label"], r["name"]))


@frappe.whitelist()
def connections(kind, name):
	"""What uses this package, Item, bundle or BOM, so it cannot be deleted yet."""
	doc = _doc(kind, name)
	keys = find(doc)
	return {"name": name, "count": len(keys), "links": _describe(keys)}


@frappe.whitelist(methods=["POST"])
def delete(kind, name):
	"""Delete it when nothing uses it; else {deleted: 0, count, links}: what to clear first."""
	doc = _doc(kind, name, "delete")
	if doc.doctype == "Item" and name in catalogue.system_items():
		frappe.throw(_("{0} is used by the app itself, so it cannot be deleted.").format(name), title=_("System Item"))
	keys = find(doc)
	if keys:
		return {"deleted": 0, "count": len(keys), "links": _describe(keys)}
	if doc.doctype == "Solar Package":
		from a3_sola.api.portal_packages import delete_package

		return delete_package(name)
	frappe.db.savepoint("portal_catalog_delete")
	try:
		# The page's checks above (an admin, his own company's record) stand in for the desk's
		# role permissions, as on the pages that save these records (api/portal_catalog).
		if doc.doctype == "BOM" and doc.docstatus == 1:
			doc.flags.ignore_permissions = True
			doc.cancel()
		for row in _own_catalogue_rows(doc):
			frappe.delete_doc("Company Item", row, ignore_permissions=True)
		frappe.delete_doc(doc.doctype, name, ignore_permissions=True)
	except frappe.LinkExistsError:
		frappe.db.rollback(save_point="portal_catalog_delete")
		frappe.clear_messages()
		keys = find(frappe.get_doc(doc.doctype, name))
		if keys:
			return {"deleted": 0, "count": len(keys), "links": _describe(keys)}
		raise
	return {"deleted": 1, "kept": []}
