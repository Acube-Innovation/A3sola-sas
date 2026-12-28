# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Items, Bundles and BOMs: an admin creates and manages ERPNext's Items,
Product Bundles and BOMs from the portal, without the desk. Admins only.

Items: the details a person needs - name, group, unit, the specification fields of a panel,
inverter or meter, the selling rate - and, for a panel, an inverter or a meter, its papers: the
data sheet, the BIS/IEC test certificate, the warranty card (the Attachments card, filed under
the types portal_attachments.OFFERED["Item"] gives). Form 2 and Form 3 read the panel's and the
inverter's papers from here (api/portal_tasks.component_files). An Item is disabled to stop
offering it; it is deleted only once nothing names it (api/catalog_delete lists what does).

Bundles: a Product Bundle - one Item sold as a set of others. A new bundle makes its own Item
(not kept in stock, as ERPNext asks) unless one of that name exists. A bundle is disabled to
stop offering it, and deleted only once no package or quotation names it (api/catalog_delete).

BOMs: what an Item is built from. A BOM in use cannot change, so saving changed lines makes a
new BOM - the Item's default from then on - and switches the old one off, as the Packages page
does (api/package_items.update_bom). Settings and packages that named the old BOM are moved to
the new one; a project keeps the BOM it was given.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt
from frappe.utils.nestedset import get_ancestors_of

from a3_sola.api import catalogue
from a3_sola.api.portal_users import _company, require_admin

#: The item groups whose Items carry papers, and the kind each makes them.
PAPER_GROUPS = {"Modules": "panel", "Inverters": "inverter", "Meters": "meter"}
#: An Item's papers, as the Attachments card offers them (api/portal_attachments.OFFERED).
PAPER_TYPES = ("Data Sheet", "Test Certificate", "Warranty Card", "Other")

#: The specification fields asked for each kind of Item, in order (custom fields on Item).
SPEC_FIELDS = {
	"panel": ("make", "capacity", "is_dcr", "dcr_certificate_no", "specification"),
	"inverter": ("make", "model", "capacity", "phase", "inverter_topology", "specification"),
	"meter": ("make", "capacity", "phase", "voltage", "specification"),
	None: ("make", "specification"),
}
#: What each kind's capacity is measured in, as a hint under the field.
CAPACITY_HINT = {"panel": "Wp, e.g. 550", "inverter": "kW, e.g. 5", "meter": "Amps, e.g. 10-60A"}
#: The Item fields this page writes: its own and every kind's specification fields.
ITEM_FIELDS = ("item_name", "item_group", "stock_uom", "description", "is_stock_item", "disabled", "gst_hsn_code")
ALL_SPEC = tuple(dict.fromkeys(f for fields in SPEC_FIELDS.values() for f in fields))

#: Where a BOM is named as configuration - a package and the settings' BOM tables - and moves to
#: its new version. A project, its tasks and orders keep the BOM they were given.
BOM_SETTINGS = (("Solar Package", "bom"), ("Solar Package Material BOM", "bom_no"),
	("Solar Package Structure BOM", "bom_no"), ("Solar Package Expense", "bom_no"),
	("Inverter Capacity BOM", "bom"), ("Panel Capacity Structure BOM", "bom"))
#: The item group ERPNext's package Items are in: not offered as a bundle's or BOM's part.
PACKAGE_GROUP = "Solar Packages"


# ------------------------------------------------------------------ shared
def _kind(item_group):
	"""The paper kind of an item group - "panel", "inverter", "meter" - from it or a parent."""
	if not item_group:
		return None
	for group in [item_group] + (get_ancestors_of("Item Group", item_group) or []):
		if group in PAPER_GROUPS:
			return PAPER_GROUPS[group]
	return None


def _groups():
	"""The item groups an Item can be put in - the leaves - labelled with their parent."""
	rows = frappe.get_all("Item Group", filters={"is_group": 0}, fields=["name", "parent_item_group"], order_by="name asc")
	return [{"value": g.name, "label": g.name + (f" ({g.parent_item_group})" if g.parent_item_group and g.parent_item_group != "All Item Groups" else ""),
		"kind": _kind(g.name)} for g in rows]


def _uoms():
	"""Units, the ones Items already use first."""
	used = frappe.get_all("Item", fields=["stock_uom"], distinct=True, pluck="stock_uom")
	rest = frappe.get_all("UOM", filters={"enabled": 1, "name": ["not in", used or [""]]}, pluck="name", order_by="name asc")
	return sorted(u for u in used if u) + rest


def _part_choices(bundles=True):
	"""Every enabled Item a bundle or BOM can list: not a package, with its name and unit. A
	bundle cannot hold another bundle, so `bundles=False` leaves them out."""
	skip = set() if bundles else set(frappe.get_all("Product Bundle", pluck="name"))
	return [{"value": i.name, "label": i.item_name or i.name, "uom": i.stock_uom, "group": i.item_group}
		for i in frappe.get_all("Item", filters=catalogue.scope({"disabled": 0, "item_group": ["!=", PACKAGE_GROUP]}),
			fields=["name", "item_name", "stock_uom", "item_group"], order_by="item_name asc", limit_page_length=0)
		if i.name not in skip]


def _rows(rows):
	"""Parts as posted - [{item_code, qty}] - checked: each an enabled Item, a positive quantity,
	one line per Item (a repeat is added to its first line)."""
	out = {}
	for row in rows or []:
		code, qty = (row.get("item_code") or "").strip(), flt(row.get("qty"))
		if not code:
			continue
		if qty <= 0:
			frappe.throw(_("Enter a quantity for {0}.").format(code), title=_("Quantity Needed"))
		if not frappe.db.exists("Item", {"name": code, "disabled": 0}):
			frappe.throw(_("Item {0} does not exist or is disabled.").format(code), title=_("Item Not Found"))
		out[code] = out.get(code, 0) + qty
	if not out:
		frappe.throw(_("Add at least one item with a quantity."), title=_("No Items"))
	return out


def _selling_list():
	from a3_sola.api.catalogue import selling_price_list

	return selling_price_list()


def _selling_rate(item, uom):
	return flt(frappe.db.get_value("Item Price", {"item_code": item, "price_list": _selling_list(), "uom": uom}, "price_list_rate")
		or frappe.db.get_value("Item Price", {"item_code": item, "price_list": _selling_list()}, "price_list_rate"))


def _set_selling_rate(item, uom, rate):
	"""The Item's price in the selling price list, added or changed."""
	price_list = _selling_list()
	name = frappe.db.get_value("Item Price", {"item_code": item, "price_list": price_list, "uom": uom}, "name")
	doc = frappe.get_doc("Item Price", name) if name else frappe.get_doc({"doctype": "Item Price", "item_code": item,
		"price_list": price_list, "uom": uom})
	doc.price_list_rate = rate
	doc.flags.ignore_permissions = True
	doc.save()


def _copy_name(label):
	"""The name a duplicate starts with: the original's, marked as a copy, to be renamed."""
	return _("{0} (copy)").format(label)


# ------------------------------------------------------------------ items
@frappe.whitelist()
def items():
	"""Every Item but the packages' own (Packages manages those): its group, unit, make, papers,
	bundle and BOM, for the list to filter in the browser."""
	require_admin()
	# A company with its own catalogue: its own Items, not the app's system Items.
	rows = frappe.get_all("Item", filters=catalogue.scope({"item_group": ["!=", PACKAGE_GROUP],
		**({"name": ["not in", list(catalogue.system_items()) or [""]]} if catalogue.scoped_company() else {})}),
		fields=["name", "item_name", "item_group", "stock_uom", "disabled", "make", "model", "capacity",
			"default_bom", "is_dcr", "phase", "inverter_topology"],
		order_by="modified desc", limit_page_length=0)
	makes = dict(frappe.get_all("Component Make", fields=["name", "make_name"], as_list=True))
	papers = {}
	for f in frappe.get_all("File", filters={"attached_to_doctype": "Item", "is_folder": 0}, fields=["attached_to_name"]):
		papers[f.attached_to_name] = papers.get(f.attached_to_name, 0) + 1
	bundles = set(frappe.get_all("Product Bundle", pluck="name"))
	kinds = {}
	for r in rows:
		if r.item_group not in kinds:
			kinds[r.item_group] = _kind(r.item_group)
		r.update({"kind": kinds[r.item_group], "make_name": makes.get(r.make) or "", "papers": papers.get(r.name, 0),
			"is_bundle": r.name in bundles})
	make_options = {r.make: makes.get(r.make) or r.make for r in rows if r.make}
	return {
		"items": rows,
		"groups": sorted({r.item_group for r in rows if r.item_group}),
		"makes": [{"value": value, "label": label} for value, label in
			sorted(make_options.items(), key=lambda option: option[1].lower())],
		"phases": sorted({r.phase for r in rows if r.kind == "inverter" and r.phase}),
		"topologies": sorted({r.inverter_topology for r in rows if r.kind == "inverter" and r.inverter_topology}),
	}


@frappe.whitelist()
def item(name=None, copy_of=None):
	"""One Item for its editor - or a new one's blanks - with the choices its fields offer.
	`copy_of`: a new Item filled in from that one (Duplicate on the list), saved only when the
	person saves it, under a name of its own."""
	require_admin()
	if copy_of and not name:
		data = item(name=copy_of)
		data["values"].update({"item_code": "", "item_name": _copy_name(data["values"].get("item_name") or copy_of), "disabled": 0})
		data.update({"name": "", "copy_of": copy_of, "is_bundle": False, "default_bom": ""})
		return data
	if name and not frappe.db.exists("Item", name):
		raise frappe.DoesNotExistError(_("Item {0} does not exist.").format(name))
	catalogue.check_item(name)
	doc = frappe.get_doc("Item", name) if name else None
	meta = frappe.get_meta("Item")
	values = {"item_code": doc.name if doc else "", **{f: (doc.get(f) if doc else None) for f in ITEM_FIELDS + ALL_SPEC if meta.has_field(f)}}
	if not doc:
		values.update({"stock_uom": "Nos", "is_stock_item": 1})
	values["selling_rate"] = _selling_rate(doc.name, doc.stock_uom) if doc else None
	specs = {}
	for f in ALL_SPEC:
		df = meta.get_field(f)
		if not df:
			continue
		spec = {"fieldname": f, "label": _(df.label), "fieldtype": df.fieldtype, "depends_on": "is_dcr" if f == "dcr_certificate_no" else ""}
		if df.fieldtype == "Select":
			spec["options"] = [o for o in (df.options or "").split("\n") if o]
		specs[f] = spec
	return {
		"name": doc.name if doc else "",
		"values": values,
		"kind": _kind(values.get("item_group")),
		"specs": specs,
		"spec_fields": {k or "": [f for f in v if f in specs] for k, v in SPEC_FIELDS.items()},
		"capacity_hint": CAPACITY_HINT,
		"groups": _groups(),
		"uoms": _uoms(),
		"makes": [{"value": m.name, "label": m.make_name or m.name} for m in
			# get_list: the admin's own company's makes only (api/permissions).
			frappe.get_list("Component Make", fields=["name", "make_name"], order_by="make_name asc", limit_page_length=0)],
		"make_types": _make_types(),
		"models": [{"value": m.name, "label": m.name} for m in frappe.get_all("Inverter Model", order_by="name asc")],
		# A dropdown while the codes are few; past that, typed in.
		"hsn": frappe.get_all("GST HSN Code", pluck="name", order_by="name asc", limit_page_length=0)
			if frappe.db.exists("DocType", "GST HSN Code") and frappe.db.count("GST HSN Code") <= 500 else [],
		"is_bundle": bool(doc and frappe.db.exists("Product Bundle", doc.name)),
		"default_bom": doc.get("default_bom") if doc else "",
		"paper_types": list(PAPER_TYPES),
	}


def _make_types():
	return frappe.get_meta("Component Make").get_field("component_type").options.split("\n")


@frappe.whitelist(methods=["POST"])
def add_make(make_name, component_type):
	"""A make the item form's list lacks, added to the admin's own company. Returns its {value, label};
	the one already there when the name and type are on file."""
	require_admin()
	make_name = (make_name or "").strip()
	if not make_name:
		frappe.throw(_("Enter the make's name."), title=_("Name Needed"))
	if component_type not in _make_types():
		frappe.throw(_("Choose the make's type."), title=_("Type Needed"))
	values = {"make_name": make_name, "company": _company(), "component_type": component_type}
	name = frappe.db.get_value("Component Make", values)
	if not name:
		name = frappe.get_doc(dict(values, doctype="Component Make", is_active=1)).insert(ignore_permissions=True).name
	return {"value": name, "label": frappe.db.get_value("Component Make", name, "make_name")}


@frappe.whitelist(methods=["POST"])
def save_item(data):
	"""Create the Item, or save its changes. Returns its name."""
	require_admin()
	data = frappe.parse_json(data) if isinstance(data, str) else frappe._dict(data or {})
	name = (data.get("name") or "").strip()
	meta = frappe.get_meta("Item")
	if name:
		catalogue.check_item(name)
		catalogue.check_editable(name)
		doc = frappe.get_doc("Item", name)
	else:
		item_name = (data.get("item_name") or "").strip()
		if not item_name:
			frappe.throw(_("Enter the item's name."), title=_("Name Needed"))
		code = (data.get("item_code") or "").strip() or item_name
		if frappe.db.exists("Item", code):
			frappe.throw(_("An item {0} already exists. Open it from the list, or give this one another code.").format(code),
				title=_("Already Exists"))
		doc = frappe.new_doc("Item")
		doc.item_code = code
	if not (data.get("item_group") or doc.item_group):
		frappe.throw(_("Choose the item group."), title=_("Group Needed"))
	for f in ITEM_FIELDS + ALL_SPEC:
		if f in data and meta.has_field(f):
			value = data.get(f)
			df = meta.get_field(f)
			if df.fieldtype == "Check":
				value = cint(value)
			elif isinstance(value, str):
				value = value.strip() or None
			doc.set(f, value)
	doc.item_name = doc.item_name or doc.item_code
	if not cint(doc.get("is_dcr")):
		doc.dcr_certificate_no = None
	doc.flags.ignore_permissions = True
	doc.save()
	rate = data.get("selling_rate")
	if rate not in (None, "") and flt(rate) >= 0 and flt(rate) != _selling_rate(doc.name, doc.stock_uom):
		_set_selling_rate(doc.name, doc.stock_uom, flt(rate))
	return {"name": doc.name, "created": not name}


@frappe.whitelist(methods=["POST"])
def set_item_disabled(name, disabled):
	"""Disable an Item - it is no longer offered - or enable it again."""
	require_admin()
	catalogue.check_item(name)
	catalogue.check_editable(name)
	frappe.db.set_value("Item", name, "disabled", cint(disabled))
	return {"name": name, "disabled": cint(disabled)}


# ------------------------------------------------------------------ bundles
@frappe.whitelist()
def bundles():
	"""Every Product Bundle: its Item, its parts and whether it is on."""
	require_admin()
	items = {i.name: i for i in frappe.get_all("Item",
		fields=["name", "item_name", "item_group"], limit_page_length=0)}
	parts = {}
	group_kinds = {}
	for p in frappe.get_all("Product Bundle Item", fields=["parent", "item_code", "qty"], order_by="idx asc", limit_page_length=0):
		item = items.get(p.item_code)
		group = item.item_group if item else None
		if group and group not in group_kinds:
			group_kinds[group] = _kind(group)
		parts.setdefault(p.parent, []).append({
			"item": p.item_code, "label": (item.item_name if item else None) or p.item_code,
			"qty": flt(p.qty), "group": group, "kind": group_kinds.get(group),
		})
	out = []
	allowed = catalogue.allowed_items()
	for b in frappe.get_all("Product Bundle",
			fields=["name", "new_item_code", "description", "disabled", "modified"], order_by="modified desc"):
		if allowed is not None and b.new_item_code not in allowed:
			continue
		item = items.get(b.new_item_code)
		out.append({"name": b.name, "item": b.new_item_code,
			"label": (item.item_name if item else None) or b.new_item_code,
			"description": b.description or "", "disabled": cint(b.disabled), "parts": parts.get(b.name, [])})
	part_items = {p["item"]: p["label"] for b in out for p in b["parts"]}
	return {
		"bundles": out,
		"part_items": [{"value": code, "label": label} for code, label in
			sorted(part_items.items(), key=lambda part: part[1].lower())],
	}


@frappe.whitelist()
def bundle(name=None, copy_of=None):
	"""One bundle for its editor - or a new one's blanks - and the Items it can list.
	`copy_of`: a new bundle with that one's items, group and description (Duplicate on the list)."""
	require_admin()
	if copy_of and not name:
		data = bundle(name=copy_of)
		data["values"].update({"item": "", "item_name": _copy_name(data["values"].get("item_name") or copy_of), "disabled": 0})
		data.update({"name": "", "copy_of": copy_of})
		return data
	doc = frappe.get_doc("Product Bundle", name) if name else None
	if doc:
		catalogue.check_item(doc.new_item_code)
	item_name = frappe.db.get_value("Item", doc.new_item_code, "item_name") if doc else ""
	return {
		"name": doc.name if doc else "",
		"values": {"item": doc.new_item_code if doc else "", "item_name": item_name or "",
			"item_group": frappe.db.get_value("Item", doc.new_item_code, "item_group") if doc else "",
			"description": doc.description if doc else "", "disabled": cint(doc.disabled) if doc else 0},
		"rows": [{"item_code": r.item_code, "qty": flt(r.qty)} for r in (doc.items if doc else [])],
		"parts": _part_choices(bundles=False),
		"groups": _groups(),
	}


@frappe.whitelist(methods=["POST"])
def save_bundle(data):
	"""Create the bundle - and its own Item, unless one of that name exists - or save its changes."""
	require_admin()
	data = frappe.parse_json(data) if isinstance(data, str) else frappe._dict(data or {})
	name = (data.get("name") or "").strip()
	rows = _rows(data.get("rows"))
	if name:
		doc = frappe.get_doc("Product Bundle", name)
		item = doc.new_item_code
		catalogue.check_item(item)
		label = (data.get("item_name") or "").strip()
		if label and label != frappe.db.get_value("Item", item, "item_name"):
			frappe.db.set_value("Item", item, "item_name", label)
	else:
		label = (data.get("item_name") or "").strip()
		if not label:
			frappe.throw(_("Enter the bundle's name."), title=_("Name Needed"))
		item = label
		if frappe.db.exists("Product Bundle", item):
			frappe.throw(_("A bundle {0} already exists. Open it from the list.").format(item), title=_("Already Exists"))
		if frappe.db.exists("Item", item):
			if cint(frappe.db.get_value("Item", item, "is_stock_item")):
				frappe.throw(_("Item {0} is kept in stock, so it cannot be a bundle. Give the bundle another name.").format(item),
					title=_("Stock Item"))
		else:
			group = data.get("item_group")
			if not group:
				frappe.throw(_("Choose the item group for the bundle."), title=_("Group Needed"))
			frappe.get_doc({"doctype": "Item", "item_code": item, "item_name": label, "item_group": group,
				"stock_uom": "Nos", "is_stock_item": 0, "include_item_in_manufacturing": 0}).insert(ignore_permissions=True)
		doc = frappe.new_doc("Product Bundle")
		doc.new_item_code = item
	if item in rows:
		frappe.throw(_("A bundle cannot list itself."), title=_("Invalid Item"))
	nested = [r for r in rows if frappe.db.exists("Product Bundle", r)]
	if nested:
		frappe.throw(_("{0} is a bundle itself. List its items instead.").format(", ".join(nested)), title=_("Bundle in a Bundle"))
	doc.description = (data.get("description") or "").strip() or None
	doc.disabled = cint(data.get("disabled"))
	doc.set("items", [{"item_code": code, "qty": qty, "uom": frappe.db.get_value("Item", code, "stock_uom")}
		for code, qty in rows.items()])
	doc.flags.ignore_permissions = True
	doc.save()
	return {"name": doc.name, "created": not name}


@frappe.whitelist(methods=["POST"])
def set_bundle_disabled(name, disabled):
	"""Disable a bundle - no longer offered - or enable it again."""
	require_admin()
	catalogue.check_item(frappe.db.get_value("Product Bundle", name, "new_item_code"))
	frappe.db.set_value("Product Bundle", name, "disabled", cint(disabled))
	return {"name": name, "disabled": cint(disabled)}


# ------------------------------------------------------------------ BOMs
def _bom_users():
	"""BOM -> what names it: packages and settings by name, projects as "project"."""
	users = {}
	for dt, field in BOM_SETTINGS:
		if not frappe.db.exists("DocType", dt):
			continue
		for row in frappe.get_all(dt, filters={field: ["is", "set"]}, fields=[field, "parent" if frappe.get_meta(dt).istable else "name"]):
			owner = row.get("parent") or row.get("name")
			users.setdefault(row.get(field), set()).add(owner)
	for field in ("material_bom", "structure_bom"):
		for row in frappe.get_all("Solar Installation", filters={field: ["is", "set"], "docstatus": ["<", 2]}, fields=[field, "name"]):
			users.setdefault(row.get(field), set()).add(row.name)
	return {k: sorted(v) for k, v in users.items()}


@frappe.whitelist()
def boms():
	"""Every BOM not cancelled: its Item, lines, cost, whether it is on and the Item's default,
	and what uses it."""
	require_admin()
	names = dict(frappe.get_all("Item", fields=["name", "item_name"], as_list=True, limit_page_length=0))
	counts = {}
	for r in frappe.get_all("BOM Item", filters={"parenttype": "BOM"}, fields=["parent"], limit_page_length=0):
		counts[r.parent] = counts.get(r.parent, 0) + 1
	users = _bom_users()
	out = []
	bom_filters = {"docstatus": ["<", 2]}
	if catalogue.bom_filter():
		bom_filters["company"] = catalogue.bom_filter()
	for b in frappe.get_all("BOM", filters=bom_filters, fields=["name", "item", "is_active", "is_default",
			"docstatus", "total_cost", "currency"], order_by="modified desc", limit_page_length=0):
		out.append({**b, "label": names.get(b.item) or b.item, "lines": counts.get(b.name, 0), "used_by": users.get(b.name, [])})
	return {"boms": out}


@frappe.whitelist()
def bom(name=None, item=None, copy_of=None):
	"""One BOM for its editor - or a new one's blanks, for `item` if given - and the Items it can list.
	`copy_of`: a new BOM with that one's lines and quantity (Duplicate on the list). The item it
	makes is left to choose: a new BOM becomes its item's default, so that is a choice made on purpose."""
	require_admin()
	if copy_of and not name:
		data = bom(name=copy_of)
		data["values"].update({"item": item or "", "is_active": 1, "is_default": 1, "docstatus": 0})
		data.update({"name": "", "copy_of": copy_of, "used_by": []})
		return data
	if name:
		catalogue.check_bom(name)
	doc = frappe.get_doc("BOM", name) if name else None
	return {
		"name": doc.name if doc else "",
		"values": {"item": doc.item if doc else (item or ""), "quantity": flt(doc.quantity) if doc else 1,
			"is_active": cint(doc.is_active) if doc else 1, "is_default": cint(doc.is_default) if doc else 1,
			"docstatus": cint(doc.docstatus) if doc else 0, "total_cost": flt(doc.total_cost) if doc else 0},
		"rows": [{"item_code": r.item_code, "qty": flt(r.qty)} for r in (doc.items if doc else [])],
		"used_by": _bom_users().get(doc.name, []) if doc else [],
		"items": [{"value": i.name, "label": i.item_name or i.name} for i in frappe.get_all("Item",
			filters=catalogue.scope({"disabled": 0}), fields=["name", "item_name"], order_by="item_name asc", limit_page_length=0)],
		"parts": _part_choices(),
	}


def _new_bom(item, quantity, rows, base=None):
	"""A submitted BOM for `item` of `rows` - costed as `base` is - the Item's default."""
	own = catalogue.scoped_company()
	# A company with its own catalogue never makes the Item's default BOM: that is site-wide,
	# and other companies use the Item. Its newest active BOM is its own (package_kits.assembly).
	bom = frappe.get_doc({"doctype": "BOM", "item": item, "quantity": flt(quantity) or 1, "is_active": 1, "is_default": 0 if own else 1,
		"with_operations": 0, "company": own or frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company"),
		"items": [{"item_code": code, "qty": qty} for code, qty in rows.items()]})
	if base:
		bom.update({k: v for k, v in frappe.db.get_value("BOM", base, ["company", "rm_cost_as_per", "buying_price_list"],
			as_dict=True).items() if v})
	# "Valuation rate not found" for each line is noise here: the parts are priced elsewhere.
	muted, frappe.flags.mute_messages = frappe.flags.mute_messages, True
	try:
		bom.insert(ignore_permissions=True)
		bom.submit()
	finally:
		frappe.flags.mute_messages = muted
	return bom


def _move_users(old, new):
	"""Packages and settings that named `old` name `new`. Returns how many moved."""
	moved = 0
	for dt, field in BOM_SETTINGS:
		if not frappe.db.exists("DocType", dt):
			continue
		for row in frappe.get_all(dt, filters={field: old}, pluck="name"):
			frappe.db.set_value(dt, row, field, new, update_modified=False)
			moved += 1
	return moved


@frappe.whitelist(methods=["POST"])
def save_bom(data):
	"""Create the BOM, or save changed lines as a new version - the Item's default from now on -
	switching the old one off. Unchanged lines change nothing."""
	require_admin()
	from a3_sola.api.package_items import changes_between

	data = frappe.parse_json(data) if isinstance(data, str) else frappe._dict(data or {})
	name = (data.get("name") or "").strip()
	rows = _rows(data.get("rows"))
	if not name:
		item = (data.get("item") or "").strip()
		if not item or not frappe.db.exists("Item", item):
			frappe.throw(_("Choose the item this BOM makes."), title=_("Item Needed"))
		if item in rows:
			frappe.throw(_("A BOM cannot list the item it makes."), title=_("Invalid Item"))
		bom = _new_bom(item, data.get("quantity"), rows)
		return {"name": bom.name, "created": 1}
	catalogue.check_bom(name)
	current = frappe.get_doc("BOM", name)
	if current.item in rows:
		frappe.throw(_("A BOM cannot list the item it makes."), title=_("Invalid Item"))
	had = {}
	for row in current.items:
		had[row.item_code] = had.get(row.item_code, 0) + flt(row.qty)
	changes = changes_between(had, rows)
	if flt(data.get("quantity") or 1) != flt(current.quantity):
		changes.append(_("Quantity: {0} → {1}").format(flt(current.quantity), flt(data.get("quantity") or 1)))
	if not changes:
		return {"name": current.name, "unchanged": 1}
	bom = _new_bom(current.item, data.get("quantity"), rows, base=current.name)
	if current.docstatus == 1:
		current.db_set({"is_active": 0, "is_default": 0})
	moved = _move_users(current.name, bom.name)
	frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": "BOM", "reference_name": bom.name,
		"content": _("Replaces {0}: {1}").format(current.name, "; ".join(changes))}).insert(ignore_permissions=True)
	return {"name": bom.name, "previous": current.name, "changes": changes, "moved": moved}


@frappe.whitelist(methods=["POST"])
def set_bom_state(name, action):
	"""`default`: the Item's default BOM. `off`: switched off - not offered any more. `on`: on again."""
	require_admin()
	catalogue.check_bom(name)
	doc = frappe.get_doc("BOM", name)
	if doc.docstatus != 1:
		frappe.throw(_("Only a submitted BOM can be changed this way."))
	if action == "default":
		# A company with its own catalogue: its newest active BOM is the one used.
		doc.is_active, doc.is_default = 1, 0 if catalogue.scoped_company() else 1
	elif action == "off":
		if _bom_users().get(name) and any(not u.startswith("SOL-INST") for u in _bom_users()[name]):
			frappe.throw(_("{0} is used by {1}. Give them another BOM first.").format(name, ", ".join(_bom_users()[name])),
				title=_("In Use"))
		doc.is_active, doc.is_default = 0, 0
	elif action == "on":
		doc.is_active = 1
	else:
		frappe.throw(_("Unknown action."))
	doc.flags.ignore_permissions = True
	doc.save()
	return {"name": doc.name, "is_active": doc.is_active, "is_default": doc.is_default}
