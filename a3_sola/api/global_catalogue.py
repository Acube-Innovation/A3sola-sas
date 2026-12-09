# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Global Catalogue page (Administration > Global Catalogue, www/a3solaportal/global-catalogue):
every global Item, bundle, BOM and package (api/catalogue: ticked Global in the desk), with whether
the admin's company has its own copy yet. The admin imports all of a kind, or the ones they tick.

The copies are made the same way as at catalogue setup (catalogue.Copier): each is the
company's own, a bundle's or BOM's Items come with it, packages arrive as drafts, and nothing
is priced. An import only ever adds, so running it again is safe.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from a3_sola.api import catalogue

#: The four kinds, in the page's tab order.
KINDS = ("items", "bundles", "boms", "packages")
#: The background import's progress, per company.
PROGRESS_KEY = "a3s_global_import::{0}"


def _ready(kind):
	"""The global records of one kind, as names."""
	if kind == "items":
		return sorted(catalogue.ready_made_items())
	if kind == "bundles":
		return list(catalogue.ready_made_bundles())
	if kind == "boms":
		return catalogue.ready_made_boms()
	return catalogue.ready_made_packages()


def _names(rows):
	return list(rows) or [""]


# ------------------------------------------------------------------ what is on offer
def listing(company):
	"""Every global record by kind - {kind: [{name, title, sub, owner, have}]} - `owner` the
	company whose record it is, `have` when the company already has its own copy."""
	copier = catalogue.Copier(company)
	mine = set(frappe.get_all("Company Item", filters={"company": company}, pluck="item"))
	platform = catalogue.platform_company()
	out = {"items": _items(copier, mine), "bundles": _bundles(copier), "boms": _boms(copier),
		"packages": _packages(company)}
	heads = {r["name"]: r["item"] for r in out["items"] + out["bundles"]}
	owners = catalogue.owners_of(set(heads.values()))
	for rows in out.values():
		for r in rows:
			if "item" in r:
				# An Item's owner: the company whose catalogue it is in (an imported copy is the
				# importer's own Item); none is the platform's.
				own = [c for c, _source in owners.get(r.pop("item"), [])]
				r["owner"] = own[0] if own else platform
			else:
				r["owner"] = r.get("owner") or platform
	return out


def _items(copier, mine):
	from a3_sola.api.portal_catalog import _kind

	names = _ready("items")
	makes = dict(frappe.get_all("Component Make", fields=["name", "make_name"], as_list=True)) \
		if frappe.db.exists("DocType", "Component Make") else {}
	has_make = frappe.get_meta("Item").has_field("make")
	fields = ["name", "item_name", "item_group", "stock_uom"] + (["make"] if has_make else [])
	out = []
	for r in frappe.get_all("Item", filters={"name": ["in", _names(names)]}, fields=fields, order_by="item_name asc"):
		kind = (_kind(r.item_group) or "").title()
		sub = " · ".join(x for x in (kind or r.item_group, makes.get(r.get("make")) or r.get("make"), r.stock_uom) if x)
		out.append({"name": r.name, "item": r.name, "title": r.item_name or r.name, "sub": sub, "group": r.item_group or "",
			"have": copier.code(r.name) in mine})
	return out


def _bundles(copier):
	out = []
	for name, items in catalogue.ready_made_bundles().items():
		head = items[0]
		title = frappe.db.get_value("Item", head, "item_name") or head
		out.append({"name": name, "item": head, "title": title, "sub": _("{0} items").format(len(items) - 1),
			"have": bool(frappe.db.exists("Product Bundle", copier.code(head)))})
	return sorted(out, key=lambda r: r["title"].lower())


def _boms(copier):
	out = []
	for name in _ready("boms"):
		item, owner = frappe.db.get_value("BOM", name, ["item", "company"])
		lines = frappe.db.count("BOM Item", {"parent": name, "parenttype": "BOM"})
		out.append({"name": name, "owner": owner, "title": frappe.db.get_value("Item", item, "item_name") or item,
			"sub": _("{0} · {1} lines").format(name, lines),
			"have": bool(frappe.db.exists("BOM", {"item": copier.code(item), "company": copier.company,
				"docstatus": ["<", 2]}))})
	return sorted(out, key=lambda r: r["title"].lower())


def _packages(company):
	names = _ready("packages")
	have = set(frappe.get_all("Solar Package", filters={"company": company}, pluck="specification_code"))
	out = []
	for p in frappe.get_all("Solar Package", filters={"name": ["in", _names(names)]},
		fields=["name", "package_name", "specification_code", "capacity_kw", "connection_type", "system_type", "tier", "company"],
		order_by="capacity_kw asc, package_name asc"):
		size = "{0:g} kW".format(flt(p.capacity_kw)) if p.capacity_kw else ""
		out.append({"name": p.name, "owner": p.company, "title": p.package_name or p.name,
			"sub": " · ".join(x for x in (size, p.connection_type, p.system_type, p.tier) if x),
			"have": bool(p.specification_code and p.specification_code in have)})
	return out


# ------------------------------------------------------------------ the import
def import_records(company, picks, progress=None):
	"""Copy the picked records - {kind: [names]} - into the company's catalogue, items first so a
	bundle, BOM or package finds them. {kind: how many were new}, and how many Items were copied
	in all (a bundle's, BOM's or package's own Items included)."""
	progress = progress or (lambda kind, n, total: None)
	copier = catalogue.Copier(company)
	copy = {"items": copier.item, "bundles": copier.bundle, "boms": copier.bom, "packages": copier.package}
	done = dict.fromkeys(KINDS, 0)
	total = sum(len(picks.get(k) or []) for k in KINDS)
	n = 0
	for kind in KINDS:
		for name in picks.get(kind) or []:
			done[kind] += copy[kind](name)
			n += 1
			if n % 5 == 0 or n == total:
				progress(kind, n, total)
	done["copied_items"] = copier.copied
	return done


def run_import(company, user, picks):
	"""The background job: import the picks, saying how far it has got."""
	key = PROGRESS_KEY.format(company)

	def progress(kind, n, total):
		frappe.cache.set_value(key, {"state": "running", "step": kind, "done": n, "total": total}, expires_in_sec=3600)

	frappe.set_user(user)
	try:
		done = import_records(company, picks, progress=progress)
		frappe.db.commit()
		frappe.cache.set_value(key, {"state": "done", "result": done}, expires_in_sec=3600)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(frappe.get_traceback(), "a3_sola: global catalogue import failed for {0}".format(company))
		frappe.cache.set_value(key, {"state": "failed", "text": _("The import did not finish. Try again; "
			"what was already copied stays.")}, expires_in_sec=3600)


def _picks(kind, names, everything):
	"""What was asked for, checked against what is on offer: {kind: [names]}."""
	kinds = KINDS if kind == "all" else (kind,)
	if any(k not in KINDS for k in kinds):
		frappe.throw(_("Choose items, bundles, BOMs or packages."))
	if isinstance(names, str):
		names = frappe.parse_json(names) if names.strip().startswith("[") else [names]
	picks = {}
	for k in kinds:
		ready = _ready(k)
		if everything:
			picks[k] = ready
		else:
			offered = set(ready)
			unknown = [n for n in names or [] if n not in offered]
			if unknown:
				frappe.throw(_("{0} is not in the global catalogue.").format(unknown[0]))
			picks[k] = [n for n in ready if n in set(names or [])]
	return {k: v for k, v in picks.items() if v}


# ------------------------------------------------------------------ the page's calls
@frappe.whitelist()
def data():
	"""The global catalogue with what the company has, and how an import is going."""
	company = catalogue._company()
	return {"lists": listing(company), "progress": frappe.cache.get_value(PROGRESS_KEY.format(company)) or {"state": "none"}}


@frappe.whitelist()
def progress():
	"""How the import is going: running, done (with what it added), failed, or none."""
	return frappe.cache.get_value(PROGRESS_KEY.format(catalogue._company())) or {"state": "none"}


@frappe.whitelist(methods=["POST"])
def start_import(kind, names=None, everything=0):
	"""Import the ticked records of one kind, every record of one kind, or (kind "all") the whole
	global catalogue - in the background, as hundreds of Items take longer than a page may wait."""
	company = catalogue._company()
	key = PROGRESS_KEY.format(company)
	if (frappe.cache.get_value(key) or {}).get("state") == "running":
		return {"state": "running"}
	picks = _picks(kind, names, cint(everything))
	if not picks:
		frappe.throw(_("Tick at least one to import."))
	total = sum(len(v) for v in picks.values())
	frappe.cache.set_value(key, {"state": "running", "step": next(iter(picks)), "done": 0, "total": total},
		expires_in_sec=3600)
	frappe.enqueue("a3_sola.api.global_catalogue.run_import", queue="long", timeout=3600, company=company,
		user=frappe.session.user, picks=picks, job_id=key, deduplicate=True, enqueue_after_commit=True)
	return {"state": "running", "total": total}
