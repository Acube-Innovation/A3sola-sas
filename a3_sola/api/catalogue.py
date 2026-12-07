# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A company's own product catalogue and selling prices.

Items, Product Bundles and Item Prices are site-wide in ERPNext. A company with its own
catalogue (the Company's `a3s_own_catalogue`, set for every tenant at provisioning) sees only
the Items listed for it in Company Item, and prices them in its own selling price list (the
Company's `a3s_selling_price_list`, "<Company> Selling"). The first company - the one the site
was set up for - has neither: it sees every Item and prices in the Selling Settings' list, as
before.

A new tenant starts with an empty catalogue and answers the catalogue setup questions
(www/a3solaportal/catalogue-setup): ready-made items, bundles, BOMs and packages are added on
request (`apply_setup`). Ready-made packages arrive as drafts and nothing arrives priced: the
tenant puts in its own prices.
"""

from contextlib import contextmanager

import frappe
from frappe import _

OWN = "a3s_own_catalogue"
PRICE_LIST = "a3s_selling_price_list"
SETUP = "a3s_catalogue_setup"
#: Where a company's catalogue row came from.
SOURCES = ("Ready-made", "Own", "Package")


# ------------------------------------------------------------------ which company
def _has(field):
	return frappe.db.has_column("Company", field)


def default_list():
	return frappe.db.get_single_value("Selling Settings", "selling_price_list") or "Standard Selling"


def user_company(user=None):
	from a3_sola.api.party_company import _user_company

	return _user_company(user or frappe.session.user)


@contextmanager
def pricing(company):
	"""Price for this company while the block runs - a package or estimate saved by whoever."""
	before = frappe.flags.get("a3s_pricing_company")
	frappe.flags.a3s_pricing_company = company or before
	try:
		yield
	finally:
		frappe.flags.a3s_pricing_company = before


def owns_catalogue(company):
	return bool(company and _has(OWN) and frappe.get_cached_value("Company", company, OWN))


def scoped_company(user=None):
	"""The company whose own catalogue this user works in; None when they see every Item."""
	company = frappe.flags.get("a3s_pricing_company") or user_company(user)
	return company if owns_catalogue(company) else None


# ------------------------------------------------------------------ prices
def selling_price_list(company=None):
	"""The price list a company sells from: its own, else the Selling Settings' list."""
	company = company or frappe.flags.get("a3s_pricing_company") or user_company()
	own = frappe.get_cached_value("Company", company, PRICE_LIST) if company and _has(PRICE_LIST) else None
	return own or default_list()


def ensure_price_list(company):
	"""The company's own selling price list, made when missing, and the Company pointed at it."""
	name = frappe.db.get_value("Company", company, PRICE_LIST) if _has(PRICE_LIST) else None
	if name and frappe.db.exists("Price List", name):
		return name
	name = "{0} Selling".format(company)
	if not frappe.db.exists("Price List", name):
		currency = frappe.db.get_value("Company", company, "default_currency") or "INR"
		doc = frappe.get_doc({"doctype": "Price List", "price_list_name": name, "currency": currency,
			"enabled": 1, "selling": 1, "buying": 0})
		doc.insert(ignore_permissions=True)
	frappe.db.set_value("Company", company, PRICE_LIST, name, update_modified=False)
	frappe.clear_document_cache("Company", company)
	return name


def set_transaction_price_list(doc, method=None):
	"""A quotation, order or invoice of a company with its own price list sells from it."""
	if not (doc.get("company") and doc.meta.has_field("selling_price_list")):
		return
	own = frappe.get_cached_value("Company", doc.company, PRICE_LIST) if _has(PRICE_LIST) else None
	if own and doc.get("selling_price_list") in (None, "", default_list()):
		doc.selling_price_list = own


# ------------------------------------------------------------------ the catalogue
def items_of(company):
	"""The company's catalogue, and the Items every company has: the expense and commission
	Items the packages and estimates are built on (setup/install.seed_expense_items)."""
	return set(frappe.get_all("Company Item", filters={"company": company}, pluck="item")) | system_items()


def system_items():
	from a3_sola.api.expenses import EXPENSE_ITEM_GROUP

	if not frappe.db.exists("Item Group", EXPENSE_ITEM_GROUP):
		return set()
	lft, rgt = frappe.db.get_value("Item Group", EXPENSE_ITEM_GROUP, ["lft", "rgt"])
	groups = frappe.get_all("Item Group", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name")
	return set(frappe.get_all("Item", filters={"item_group": ["in", groups]}, pluck="name"))


def others_own():
	"""Items another company with its own catalogue made itself: not offered to the rest."""
	scoped = [c for c in frappe.get_all("Company", filters={OWN: 1}, pluck="name")] if _has(OWN) else []
	if not scoped:
		return set()
	return set(frappe.get_all("Company Item", filters={"company": ["in", scoped], "source": ["in", ["Own", "Package"]]},
		pluck="item"))


def item_filter(user=None):
	"""A name filter for Item lists: ["in", the catalogue] for a company with its own, ["not in",
	other companies' own Items] for the rest, None for a login that sees every company."""
	company = scoped_company(user)
	if company:
		return ["in", list(items_of(company)) or [""]]
	from a3_sola.api.permissions import get_permitted_companies

	if get_permitted_companies(user) is None and not frappe.flags.get("a3s_pricing_company"):
		return None
	hidden = others_own()
	return ["not in", list(hidden)] if hidden else None


def scope(filters, field="name", user=None):
	"""These filters, narrowed to the Items this user's company may use."""
	cond = item_filter(user)
	if not cond:
		return filters
	filters = dict(filters or {})
	have = filters.get(field)
	if have is None:
		filters[field] = cond
	elif isinstance(have, (list, tuple)) and have[0] == "in":
		allowed = allowed_items(user)
		filters[field] = ["in", [n for n in have[1] if n in allowed] or [""]]
	return filters


def allowed_items(user=None):
	"""The set of Items this user's company may use, or None for every Item."""
	cond = item_filter(user)
	if not cond:
		return None
	if cond[0] == "in":
		return set(cond[1])
	return set(frappe.get_all("Item", filters={"name": ["not in", cond[1]]}, pluck="name"))


def bom_filter(user=None):
	"""A company filter for BOM lists: a company with its own catalogue sees its own BOMs."""
	company = scoped_company(user)
	if company:
		return company
	from a3_sola.api.permissions import get_permitted_companies

	if get_permitted_companies(user) is None:
		return None
	scoped = frappe.get_all("Company", filters={OWN: 1}, pluck="name") if _has(OWN) else []
	return ["not in", scoped] if scoped else None


def adopt(company, items, source="Own"):
	"""List these Items in the company's catalogue; those already there keep their source."""
	if not owns_catalogue(company):
		return []
	items = {i for i in items or [] if i}
	have = set(frappe.get_all("Company Item", filters={"company": company, "item": ["in", list(items) or [""]]},
		pluck="item"))
	added = []
	for item in sorted(items - have):
		if not frappe.db.exists("Item", item):
			continue
		frappe.get_doc({"doctype": "Company Item", "company": company, "item": item, "source": source}).insert(
			ignore_permissions=True)
		added.append(item)
	return added


# ------------------------------------------------------------------ doc events
def adopt_new_item(doc, method=None):
	"""An Item made by someone of a company with its own catalogue is in that catalogue."""
	company = scoped_company()
	if company:
		adopt(company, [doc.name], "Package" if doc.get("item_group") == _package_group() else "Own")


def adopt_bundle(doc, method=None):
	company = scoped_company()
	if company:
		adopt(company, [doc.new_item_code] + [r.item_code for r in doc.get("items") or []], "Own")


def adopt_bom(doc, method=None):
	if owns_catalogue(doc.get("company")):
		adopt(doc.company, [doc.item] + [r.item_code for r in doc.get("items") or []], "Own")


def keep_default_bom(doc, method=None):
	"""A BOM of a company with its own catalogue is never the Item's default: ERPNext makes the
	first BOM of an Item its default, and the Item's default BOM is every other company's."""
	if not owns_catalogue(doc.get("company")):
		return
	if doc.get("is_default"):
		doc.db_set("is_default", 0, update_modified=False)
	if frappe.db.get_value("Item", doc.item, "default_bom") == doc.name:
		scoped = frappe.get_all("Company", filters={OWN: 1}, pluck="name")
		other = frappe.db.get_value("BOM", {"item": doc.item, "is_default": 1, "docstatus": 1, "is_active": 1,
			"company": ["not in", scoped or [""]]}, "name")
		frappe.db.set_value("Item", doc.item, "default_bom", other, update_modified=False)


def adopt_package(doc, method=None):
	"""Every Item a package's rows name is in its company's catalogue."""
	if not owns_catalogue(doc.get("company")):
		return
	from a3_sola.api.package_kits import TABLES

	items = [doc.get("item")]
	for table, spec in TABLES.items():
		items += [row.get(spec["item"]) for row in doc.get(table) or []]
	adopt(doc.company, items, "Own")


def _package_group():
	from a3_sola.api.package_items import PACKAGE_GROUP

	return PACKAGE_GROUP


# ------------------------------------------------------------------ a new company
def start(company):
	"""A tenant company gets its own catalogue and price list, and its setup questions."""
	for field in (OWN, PRICE_LIST, SETUP):
		if not _has(field):
			return
	ensure_price_list(company)
	values = {OWN: 1}
	if not frappe.db.get_value("Company", company, SETUP):
		values[SETUP] = "Pending"
	frappe.db.set_value("Company", company, values, update_modified=False)
	frappe.clear_document_cache("Company", company)


def setup_pending(company):
	return bool(company and _has(SETUP) and frappe.db.get_value("Company", company, SETUP) == "Pending")


# ------------------------------------------------------------------ what is on offer
def ready_made_items():
	"""Items any company may take: not a package's own Item, not another company's own make."""
	return set(frappe.get_all("Item", filters={"disabled": 0, "item_group": ["!=", _package_group()]},
		pluck="name")) - others_own() - system_items()


def ready_made_bundles():
	"""Product Bundles made of ready-made Items only: {bundle: [its Items]}."""
	ready = ready_made_items() | system_items()
	out = {}
	filters = {"disabled": 0} if frappe.get_meta("Product Bundle").has_field("disabled") else {}
	for b in frappe.get_all("Product Bundle", filters=filters, fields=["name", "new_item_code"]):
		parts = frappe.get_all("Product Bundle Item", filters={"parent": b.name, "parenttype": "Product Bundle"},
			pluck="item_code")
		items = [b.new_item_code] + parts
		if all(i in ready for i in items):
			out[b.name] = items
	return out


def ready_made_boms():
	"""The first company's active BOMs, made of ready-made Items: the ones a tenant may copy."""
	from a3_sola.setup.install import default_company

	ready = ready_made_items() | system_items()
	out, seen = [], set()
	# One per Item: its default, else its newest.
	for b in frappe.get_all("BOM", filters={"company": default_company(), "is_active": 1, "docstatus": 1},
		fields=["name", "item"], order_by="is_default desc, creation desc"):
		if b.item in seen:
			continue
		seen.add(b.item)
		parts = frappe.get_all("BOM Item", filters={"parent": b.name, "parenttype": "BOM"}, pluck="item_code")
		if b.item in ready and all(p in ready for p in parts):
			out.append(b.name)
	return out


def offer():
	"""How many of each kind are on offer, for the setup questions."""
	from a3_sola.setup import seed_data

	return {"items": len(ready_made_items()), "bundles": len(ready_made_bundles()), "boms": len(ready_made_boms()),
		"packages": len(seed_data.SOLAR_PACKAGES)}


# ------------------------------------------------------------------ the answers
def apply_setup(company, items=False, bundles=False, boms=False, packages=False):
	"""Add what the company asked for to its catalogue. Only ever adds; safe to run again."""
	done = {"items": 0, "bundles": 0, "boms": 0, "packages": 0}
	if items:
		done["items"] = len(adopt(company, ready_made_items(), "Ready-made"))
	if bundles:
		have = items_of(company)
		for parts in ready_made_bundles().values():
			done["bundles"] += 1 if parts[0] not in have else 0
			adopt(company, parts, "Ready-made")
	if boms:
		done["boms"] = _copy_boms(company)
	if packages:
		done["packages"] = _seed_packages(company)
	done["have"] = {"items": frappe.db.count("Company Item", {"company": company}),
		"packages": frappe.db.count("Solar Package", {"company": company})}
	frappe.db.set_value("Company", company, SETUP, "Done", update_modified=False)
	frappe.clear_document_cache("Company", company)
	return done


def _copy_boms(company):
	"""A copy of each ready-made BOM for the company - not the Items' default BOM, which stays the
	first company's - its Items in the company's catalogue."""
	copied = 0
	for name in ready_made_boms():
		source = frappe.get_doc("BOM", name)
		if frappe.db.exists("BOM", {"item": source.item, "company": company, "docstatus": ["<", 2]}):
			continue
		bom = frappe.copy_doc(source)
		bom.company = company
		bom.is_default = 0
		bom.is_active = 1
		bom.flags.ignore_permissions = True
		for field in ("project", "routing"):
			if bom.meta.has_field(field):
				bom.set(field, None)
		bom.rm_cost_as_per = "Valuation Rate"
		bom.insert()
		bom.submit()
		adopt(company, [bom.item] + [r.item_code for r in bom.items], "Ready-made")
		copied += 1
	return copied


def _seed_packages(company):
	from a3_sola.setup.install import seed_packages

	before = frappe.db.count("Solar Package", {"company": company})
	seed_packages(company)
	return frappe.db.count("Solar Package", {"company": company}) - before


# ------------------------------------------------------------------ the page's calls
def _require_admin():
	from a3_sola.api.portal_users import require_admin

	require_admin()


@frappe.whitelist()
def status():
	_require_admin()
	company = user_company()
	if not owns_catalogue(company):
		frappe.throw(_("Your company uses the shared catalogue."))
	return {"company": company, "pending": setup_pending(company), "offer": offer(),
		"have": {"items": frappe.db.count("Company Item", {"company": company}),
			"packages": frappe.db.count("Solar Package", {"company": company})}}


@frappe.whitelist(methods=["POST"])
def apply(items=0, bundles=0, boms=0, packages=0):
	_require_admin()
	company = user_company()
	if not owns_catalogue(company):
		frappe.throw(_("Your company uses the shared catalogue."))
	from frappe.utils import cint

	return apply_setup(company, cint(items), cint(bundles), cint(boms), cint(packages))


# ------------------------------------------------------------------ guards for the editors
def check_item(item, user=None):
	"""Refuse an Item outside this user's company's catalogue."""
	allowed = allowed_items(user)
	if item and allowed is not None and item not in allowed:
		raise frappe.PermissionError(_("Item {0} is not in your catalogue.").format(item))


def shared(item, user=None):
	"""Whether a company with its own catalogue took this Item ready-made: its details are every
	company's, so it changes only its own price."""
	company = scoped_company(user)
	return bool(company and frappe.db.get_value("Company Item", {"company": company, "item": item}, "source") == "Ready-made")


def drop(item, user=None):
	"""Take an Item out of this user's company's catalogue."""
	company = scoped_company(user)
	if company:
		frappe.db.delete("Company Item", {"company": company, "item": item})


def check_bom(bom, user=None):
	company = scoped_company(user)
	if company and frappe.db.get_value("BOM", bom, "company") != company:
		raise frappe.PermissionError(_("BOM {0} is not your company's.").format(bom))
