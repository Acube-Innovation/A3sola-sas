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
(www/a3solaportal/catalogue-setup): the global items, bundles, BOMs and packages - those the
platform team ticked Global (`a3s_global`) in the desk - are added on request (`apply_setup`). Each is a copy the tenant owns - an Item "<code> - <company abbr>",
its make and tax templates the tenant's own; a bundle or BOM of the copied Items - so nothing
the tenant has is linked to another company's, and a change it makes stays its own.
Ready-made packages arrive as drafts and nothing arrives priced: the tenant puts in its own.

Shared by every company on purpose: the system Items the app's own logic names (the expense
and commission Items, the job structure Item) - a tenant uses them but cannot change them.
"""

from contextlib import contextmanager

import frappe
from frappe import _

OWN = "a3s_own_catalogue"
PRICE_LIST = "a3s_selling_price_list"
SETUP = "a3s_catalogue_setup"
#: Where a company's catalogue row came from.
SOURCES = ("Ready-made", "Own", "Package")
#: The background job's progress, per company.
PROGRESS_KEY = "a3s_catalogue_setup::{0}"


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
	"""The Items the app's own logic names, every company's: the expense and commission Items
	(setup/install.seed_expense_items) and the job structure Item (api/design_freeze)."""
	from a3_sola.api.design_freeze import JOB_STRUCTURE_ITEM
	from a3_sola.api.expenses import EXPENSE_ITEM_GROUP

	out = {JOB_STRUCTURE_ITEM} if frappe.db.exists("Item", JOB_STRUCTURE_ITEM) else set()
	if not frappe.db.exists("Item Group", EXPENSE_ITEM_GROUP):
		return out
	lft, rgt = frappe.db.get_value("Item Group", EXPENSE_ITEM_GROUP, ["lft", "rgt"])
	groups = frappe.get_all("Item Group", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name")
	return out | set(frappe.get_all("Item", filters={"item_group": ["in", groups]}, pluck="name"))


def others_own():
	"""Every Item in the catalogue of a company with its own: that company's alone."""
	scoped = [c for c in frappe.get_all("Company", filters={OWN: 1}, pluck="name")] if _has(OWN) else []
	if not scoped:
		return set()
	return set(frappe.get_all("Company Item", filters={"company": ["in", scoped]}, pluck="item")) - system_items()


def item_filter(user=None):
	"""A name filter for Item lists: ["in", the catalogue] for a company with its own, ["not in",
	other companies' own Items] for the rest - a login that sees every company (Administrator)
	too: a company's own catalogue is its own, and is opened by logging in as one of its people.
	None when no company keeps its own."""
	company = scoped_company(user)
	if company:
		return ["in", list(items_of(company)) or [""]]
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
		return filters
	# Already filtered on the field: keep what both allow.
	allowed = allowed_items(user)
	if isinstance(have, (list, tuple)) and have and have[0] == "in":
		kept = [n for n in have[1] if n in allowed]
	elif isinstance(have, (list, tuple)) and have and have[0] == "not in":
		kept = [n for n in allowed if n not in set(have[1])]
	elif isinstance(have, str):
		kept = [have] if have in allowed else []
	else:
		kept = sorted(allowed)
		frappe.log_error("a3_sola: catalogue.scope cannot combine {0!r}".format(have))
	filters[field] = ["in", kept or [""]]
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
	"""A company filter for BOM lists: a company with its own catalogue sees its own BOMs; the
	rest - Administrator too - every BOM but those companies' own (item_filter)."""
	company = scoped_company(user)
	if company:
		return company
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
	company = doc.flags.get("a3s_company") or scoped_company()
	if company:
		adopt(company, [doc.name], doc.flags.get("a3s_source")
			or ("Package" if doc.get("item_group") == _package_group() else "Own"))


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
	"""A package's own Item is in its company's catalogue."""
	if owns_catalogue(doc.get("company")) and doc.get("item"):
		adopt(doc.company, [doc.item], "Package")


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
GLOBAL = "a3s_global"


def _global(doctype):
	return frappe.db.has_column(doctype, GLOBAL)


def ready_made_items():
	"""The global Items: ticked Global, enabled, not a package's own Item or a system Item. The
	platform's own, or a client's that the platform team shared."""
	if not _global("Item"):
		return set()
	return set(frappe.get_all("Item", filters={GLOBAL: 1, "disabled": 0, "item_group": ["!=", _package_group()]},
		pluck="name")) - system_items()


def ready_made_bundles():
	"""The global Product Bundles whose Items are all global or system Items: {bundle: [its Items]}."""
	if not _global("Product Bundle"):
		return {}
	ready = ready_made_items() | system_items()
	out = {}
	filters = {GLOBAL: 1}
	if frappe.get_meta("Product Bundle").has_field("disabled"):
		filters["disabled"] = 0
	for b in frappe.get_all("Product Bundle", filters=filters, fields=["name", "new_item_code"]):
		parts = frappe.get_all("Product Bundle Item", filters={"parent": b.name, "parenttype": "Product Bundle"},
			pluck="item_code")
		items = [b.new_item_code] + parts
		if all(i in ready for i in items):
			out[b.name] = items
	return out


def ready_made_boms():
	"""The global BOMs whose Items are all global or system Items, one per Item."""
	if not _global("BOM"):
		return []
	ready = ready_made_items() | system_items()
	out, seen = [], set()
	for b in frappe.get_all("BOM", filters={GLOBAL: 1, "is_active": 1, "docstatus": 1},
		fields=["name", "item"], order_by="is_default desc, creation desc"):
		if b.item in seen:
			continue
		seen.add(b.item)
		parts = frappe.get_all("BOM Item", filters={"parent": b.name, "parenttype": "BOM"}, pluck="item_code")
		if b.item in ready and all(p in ready for p in parts):
			out.append(b.name)
	return out


def ready_made_packages():
	"""The global Solar Packages: the platform's own, or a client's that the platform team shared."""
	if not _global("Solar Package"):
		return []
	return frappe.get_all("Solar Package", filters={GLOBAL: 1}, pluck="name", order_by="capacity_kw asc, name asc")


def preview():
	"""What each question would bring, for the setup page: counts, what kind of items, a few
	bundle and BOM names, and the package sizes."""
	from a3_sola.api.portal_catalog import _kind

	out = offer()
	items = ready_made_items()
	kinds = {}
	for group in frappe.get_all("Item", filters={"name": ["in", list(items) or [""]]}, pluck="item_group"):
		kind = _kind(group) or "other"
		kinds[kind] = kinds.get(kind, 0) + 1
	out["item_kinds"] = [{"label": label, "count": kinds[key]} for key, label in
		(("panel", _("Panels")), ("inverter", _("Inverters")), ("meter", _("Meters")), ("other", _("Other parts")))
		if kinds.get(key)]
	bundles = ready_made_bundles()
	out["bundle_names"] = [frappe.db.get_value("Item", parts[0], "item_name") or parts[0] for parts in list(bundles.values())[:3]]
	out["bom_names"] = [frappe.db.get_value("Item", frappe.db.get_value("BOM", b, "item"), "item_name") for b in ready_made_boms()[:3]]
	packages = ready_made_packages()
	out["package_sizes"] = sorted({frappe.utils.flt(k) for k in frappe.get_all("Solar Package",
		filters={"name": ["in", packages or [""]]}, pluck="capacity_kw") if k})
	return out


def offer():
	"""What is on offer, for the setup questions: how many of each, and the packages' sizes."""
	packages = ready_made_packages()
	kw = sorted({frappe.utils.flt(k) for k in frappe.get_all("Solar Package", filters={"name": ["in", packages or [""]]},
		pluck="capacity_kw") if k})
	return {"items": len(ready_made_items()), "bundles": len(ready_made_bundles()), "boms": len(ready_made_boms()),
		"packages": len(packages), "kw": [kw[0], kw[-1]] if kw else []}


# ------------------------------------------------------------------ ticking Global in the desk
def _mark_global(items):
	"""Tick these Items Global too: a global bundle, BOM or package brings its Items with it."""
	system = system_items()
	marked = []
	for item in {i for i in items if i and i not in system}:
		if frappe.db.exists("Item", item) and not frappe.db.get_value("Item", item, GLOBAL):
			frappe.db.set_value("Item", item, GLOBAL, 1)
			marked.append(item)
	if marked:
		frappe.msgprint(_("Also ticked Global, as part of it: {0}").format(", ".join(sorted(marked)[:20])
			+ (" …" if len(marked) > 20 else "")), alert=True)


# Any company's record may be Global - the platform's own or a client's - and every other
# company may then import its own copy (Copier). A copy is never Global itself.
def global_item(doc, method=None):
	"""Nothing to check: any Item may be Global."""


def global_bundle(doc, method=None):
	if doc.get(GLOBAL):
		_mark_global([doc.new_item_code] + [r.item_code for r in doc.get("items") or []])


def global_bom(doc, method=None):
	if doc.get(GLOBAL):
		_mark_global([doc.item] + [r.item_code for r in doc.get("items") or []])


def global_package(doc, method=None):
	"""A global package's Items and BOMs are global too."""
	if not doc.get(GLOBAL):
		return
	items, boms = [], []
	for table in doc.meta.get_table_fields():
		for row in doc.get(table.fieldname) or []:
			for f in frappe.get_meta(table.options).fields:
				if f.fieldtype == "Link" and f.options == "Item":
					items.append(row.get(f.fieldname))
				elif f.fieldtype == "Link" and f.options == "BOM" and row.get(f.fieldname):
					boms.append(row.get(f.fieldname))
	for bom in set(boms):
		if frappe.db.get_value("BOM", bom, "docstatus") == 1 and not frappe.db.get_value("BOM", bom, GLOBAL):
			frappe.db.set_value("BOM", bom, GLOBAL, 1)
		items += [frappe.db.get_value("BOM", bom, "item")] + frappe.get_all("BOM Item", filters={"parent": bom}, pluck="item_code")
	_mark_global(items)


# ------------------------------------------------------------------ the answers
def apply_setup(company, items=False, bundles=False, boms=False, packages=False, progress=None):
	"""Copy what the company asked for into its catalogue. Only ever adds; safe to run again.
	`progress(step, done, total)` hears how far it has got: step is items, bundles, boms or packages."""
	progress = progress or (lambda step, n, total: None)
	copier = Copier(company)
	done = {"items": 0, "bundles": 0, "boms": 0, "packages": 0}
	work = [("items", sorted(ready_made_items()) if items else [], copier.item),
		("bundles", list(ready_made_bundles()) if bundles else [], copier.bundle),
		("boms", ready_made_boms() if boms else [], copier.bom),
		("packages", ready_made_packages() if packages else [], copier.package)]
	total, n = sum(len(names) for _step, names, _copy in work), 0
	for step, names, copy in work:
		for name in names:
			done[step] += copy(name)
			n += 1
			if n % 5 == 0 or n == total:
				progress(step, n, total)
	done["copied_items"] = copier.copied
	done["have"] = {"items": frappe.db.count("Company Item", {"company": company}),
		"packages": frappe.db.count("Solar Package", {"company": company})}
	frappe.db.set_value("Company", company, SETUP, "Done", update_modified=False)
	frappe.clear_document_cache("Company", company)
	return done


class Copier:
	"""Makes the company's own copies of ready-made Items, bundles and BOMs.

	An Item's copy is "<code> - <company abbr>" with the same name, so the company and its
	printed documents read the same; its make and tax templates are the company's own of the
	same name, and its papers (datasheets, certificates) are attached to it afresh. Nothing on
	it names the Item it came from, and no price comes with it.
	"""

	#: Item tables that name another company's records, or must be unique: left empty.
	CLEARED = ("barcodes", "reorder_levels", "supplier_items", "customer_items", "item_defaults", "taxes")

	def __init__(self, company):
		self.company = company
		self.abbr = frappe.db.get_value("Company", company, "abbr")
		self.system = system_items()
		self.copied = 0
		self._owners = {}
		self._scoped = frappe.get_all("Company", filters={OWN: 1}, pluck="name") if _has(OWN) else []
		self._makes = {}
		self._taxes = {}
		self.warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0, "disabled": 0,
			"warehouse_name": "Stores"}, "name") or frappe.db.get_value("Warehouse", {"company": company,
			"is_group": 0, "disabled": 0}, "name", order_by="creation asc")

	def code(self, original):
		"""The company's copy's code: "<code> - <abbr>". A client's Item already ends in its own
		company's abbr, which is dropped first, so it reads "<code> - <abbr>" and not twice suffixed;
		the company's own Item is its own copy."""
		if original in self.system:
			return original
		base = original
		owner = self._owner_abbr(original)
		if owner and original.endswith(" - " + owner):
			base = original[: -len(" - " + owner)]
		return "{0} - {1}".format(base, self.abbr)

	def _owner_abbr(self, item):
		"""The abbr of the company with its own catalogue whose Item this is, if any."""
		if item not in self._owners:
			company = frappe.db.get_value("Company Item", {"item": item, "company": ["in", self._scoped]}, "company") \
				if self._scoped else None
			self._owners[item] = frappe.get_cached_value("Company", company, "abbr") if company else None
		return self._owners[item]

	def item(self, original):
		"""The company's copy of an Item, made when missing. 1 when made now, else 0."""
		code = self.code(original)
		if code == original:
			return 0
		if frappe.db.exists("Item", code):
			adopt(self.company, [code], "Ready-made")
			return 0
		source = frappe.get_doc("Item", original)
		doc = frappe.copy_doc(source)
		doc.item_code = code
		doc.name = None
		doc.set(GLOBAL, 0)
		doc.item_name = source.item_name
		doc.default_bom = None
		# ERPNext prices a new Item's standard rate in the default price list: the company's
		# prices are its own, put in by it.
		doc.standard_rate = 0
		doc.opening_stock = 0
		for table in self.CLEARED:
			doc.set(table, [])
		# ERPNext fills a new Item's default warehouse from Stock Settings - the first company's.
		doc.append("item_defaults", {"company": self.company, "default_warehouse": self.warehouse})
		for row in source.get("taxes") or []:
			template = self._tax(row.item_tax_template)
			if template:
				doc.append("taxes", {"item_tax_template": template, "tax_category": row.tax_category,
					"valid_from": row.valid_from, "minimum_net_rate": row.minimum_net_rate,
					"maximum_net_rate": row.maximum_net_rate})
		if doc.meta.has_field("make") and source.get("make"):
			doc.make = self._make(source.make)
		doc.flags.ignore_permissions = True
		doc.flags.a3s_company = self.company
		doc.flags.a3s_source = "Ready-made"
		doc.insert()
		self._papers(original, code)
		self.copied += 1
		return 1

	def bundle(self, name):
		"""The company's copy of a Product Bundle, of its copies of the Items. 1 when made now."""
		source = frappe.get_doc("Product Bundle", name)
		for code in [source.new_item_code] + [r.item_code for r in source.items]:
			self.item(code)
		new_item = self.code(source.new_item_code)
		if frappe.db.exists("Product Bundle", new_item):
			return 0
		doc = frappe.copy_doc(source)
		doc.new_item_code = new_item
		doc.name = None
		doc.set(GLOBAL, 0)
		for row in doc.items:
			row.item_code = self.code(row.item_code)
		doc.flags.ignore_permissions = True
		doc.insert()
		return 1

	def bom(self, name):
		"""The company's copy of a BOM, of its copies of the Items - never the Item's default."""
		source = frappe.get_doc("BOM", name)
		for code in [source.item] + [r.item_code for r in source.items]:
			self.item(code)
		item = self.code(source.item)
		if frappe.db.exists("BOM", {"item": item, "company": self.company, "docstatus": ["<", 2]}):
			return 0
		bom = frappe.copy_doc(source)
		bom.update({"item": item, "company": self.company, "is_default": 0, "is_active": 1,
			"rm_cost_as_per": "Valuation Rate", "buying_price_list": None, GLOBAL: 0})
		for field in ("project", "routing"):
			if bom.meta.has_field(field):
				bom.set(field, None)
		for row in bom.items:
			row.item_code = self.code(row.item_code)
			row.bom_no = None
		bom.flags.ignore_permissions = True
		muted, frappe.flags.mute_messages = frappe.flags.mute_messages, True
		try:
			bom.insert()
			bom.submit()
		finally:
			frappe.flags.mute_messages = muted
		return 1

	#: A company's own record of the same name, by these fields, for a link a package copies.
	SAME = {"Component Make": ("make_name", "component_type"), "Component Technology": ("technology_name", "component_type"),
		"Roof Type": ("roof_type",), "Billing Milestone Template": ("template_name",)}

	def package(self, name):
		"""The company's copy of a global package, as a Draft with no prices: its Items and BOMs
		the company's copies, its makes, roof type and payment terms the company's own."""
		source = frappe.get_doc("Solar Package", name)
		if frappe.db.exists("Solar Package", {"company": self.company, "specification_code": source.specification_code}):
			return 0
		doc = frappe.copy_doc(source)
		doc.update({"company": self.company, "status": "Draft", "is_active": 1, "item": None, "bom": None, GLOBAL: 0})
		doc.set("pricing_options", [])
		self._relink(doc)
		for table in doc.meta.get_table_fields():
			for row in doc.get(table.fieldname) or []:
				self._relink(row)
		doc.flags.ignore_permissions = True
		doc.flags.ignore_pricing_options = True
		doc.insert()
		return 1

	def _relink(self, row):
		"""One record's links made the company's own, and its prices cleared."""
		for f in row.meta.fields:
			value = row.get(f.fieldname)
			if f.fieldtype == "Currency":
				row.set(f.fieldname, 0)
			if not value or f.fieldtype != "Link" or f.fieldname == "company":
				continue
			if f.options == "Item":
				self.item(value)
				row.set(f.fieldname, self.code(value))
			elif f.options == "BOM":
				row.set(f.fieldname, self._bom_copy(value))
			elif f.options in self.SAME:
				row.set(f.fieldname, self._same(f.options, value))
			elif f.options == "Inverter Model":
				# A site-wide price-list model: its make and rate would come back on save. The row
				# keeps its typed specification, make and size instead.
				row.set(f.fieldname, None)
			elif frappe.get_meta(f.options).has_field("company"):
				row.set(f.fieldname, None)

	def _bom_copy(self, bom):
		self.bom(bom)
		item = self.code(frappe.db.get_value("BOM", bom, "item"))
		return frappe.db.get_value("BOM", {"item": item, "company": self.company, "docstatus": 1, "is_active": 1}, "name",
			order_by="modified desc")

	def _same(self, doctype, value):
		key = (doctype, value)
		if key not in self._makes:
			fields = self.SAME[doctype]
			values = frappe.db.get_value(doctype, value, list(fields), as_dict=True)
			own = frappe.db.get_value(doctype, {**{f: values[f] for f in fields if values.get(f)},
				"company": self.company}, "name") if values else None
			self._makes[key] = own or (self._copy_master(doctype, value) if values else None)
		return self._makes[key]

	def _copy_master(self, doctype, value):
		"""The company's own copy of a make, technology, roof type or payment terms it has none of."""
		source = frappe.get_doc(doctype, value)
		doc = frappe.copy_doc(source)
		doc.company = self.company
		doc.name = None
		for table in doc.meta.get_table_fields():
			for row in doc.get(table.fieldname) or []:
				for f in row.meta.fields:
					if f.fieldtype == "Link" and row.get(f.fieldname) and f.options in self.SAME:
						row.set(f.fieldname, self._same(f.options, row.get(f.fieldname)))
		for f in doc.meta.fields:
			if f.fieldtype == "Link" and doc.get(f.fieldname) and f.options in self.SAME and f.options != doctype:
				doc.set(f.fieldname, self._same(f.options, doc.get(f.fieldname)))
		doc.flags.ignore_permissions = True
		doc.insert()
		return doc.name

	def _make(self, make):
		"""The company's Component Make of the same name and kind as another company's."""
		if make not in self._makes:
			name, kind = frappe.db.get_value("Component Make", make, ["make_name", "component_type"]) or (None, None)
			filters = {"make_name": name, "company": self.company}
			if kind:
				filters["component_type"] = kind
			self._makes[make] = (frappe.db.get_value("Component Make", filters, "name")
				or self._copy_master("Component Make", make)) if name else None
		return self._makes[make]

	def _tax(self, template):
		"""The company's Item Tax Template of the same title as another company's."""
		if template not in self._taxes:
			title = frappe.db.get_value("Item Tax Template", template, "title")
			self._taxes[template] = frappe.db.get_value("Item Tax Template", {"title": title, "company": self.company,
				"disabled": 0}, "name") if title else None
		return self._taxes[template]

	def _papers(self, original, code):
		"""The Item's papers attached to the copy: a File of its own, of the same file."""
		for f in frappe.get_all("File", filters={"attached_to_doctype": "Item", "attached_to_name": original, "is_folder": 0},
				fields=["file_name", "file_url", "is_private", "attached_to_field", "folder"]):
			frappe.get_doc({"doctype": "File", "file_name": f.file_name, "file_url": f.file_url, "is_private": f.is_private,
				"attached_to_doctype": "Item", "attached_to_name": code, "attached_to_field": f.attached_to_field,
				"folder": f.folder}).insert(ignore_permissions=True)


def run_setup(company, user, answers):
	"""The background job: copy the answers in, saying how far it has got."""
	key = PROGRESS_KEY.format(company)

	def progress(step, n, total):
		frappe.cache.set_value(key, {"state": "running", "step": step, "done": n, "total": total}, expires_in_sec=3600)

	frappe.set_user(user)
	try:
		done = apply_setup(company, progress=progress, **answers)
		frappe.db.commit()
		frappe.cache.set_value(key, {"state": "done", "result": done}, expires_in_sec=3600)
	except Exception:
		frappe.db.rollback()
		frappe.log_error(frappe.get_traceback(), "a3_sola: catalogue setup failed for {0}".format(company))
		frappe.cache.set_value(key, {"state": "failed", "text": _("The catalogue could not be set up. Try again, "
			"or ask us to help.")}, expires_in_sec=3600)


# ------------------------------------------------------------------ the page's calls
def _require_admin():
	from a3_sola.api.portal_users import require_admin

	require_admin()


def _company():
	_require_admin()
	company = user_company()
	if not owns_catalogue(company):
		frappe.throw(_("Your company uses the shared catalogue."))
	return company


@frappe.whitelist()
def progress():
	"""How the setup job is going: running (with what it is doing), done (with what it added),
	failed, or none."""
	return frappe.cache.get_value(PROGRESS_KEY.format(_company())) or {"state": "none"}


@frappe.whitelist(methods=["POST"])
def apply(items=0, bundles=0, boms=0, packages=0):
	"""Start copying the answers in, in the background: hundreds of Items take longer than a page
	may wait."""
	from frappe.utils import cint

	company = _company()
	key = PROGRESS_KEY.format(company)
	if (frappe.cache.get_value(key) or {}).get("state") == "running":
		return {"state": "running"}
	answers = {"items": cint(items), "bundles": cint(bundles), "boms": cint(boms), "packages": cint(packages)}
	if not any(answers.values()):
		# Skipped: nothing to copy, so setup is done now, and the dashboard opens straight away.
		frappe.db.set_value("Company", company, SETUP, "Done", update_modified=False)
		frappe.clear_document_cache("Company", company)
		return {"state": "done"}
	frappe.cache.set_value(key, {"state": "running", "step": "items", "done": 0, "total": 0}, expires_in_sec=3600)
	frappe.enqueue("a3_sola.api.catalogue.run_setup", queue="long", timeout=1800, company=company,
		user=frappe.session.user, answers=answers, job_id=key, deduplicate=True, enqueue_after_commit=True)
	return {"state": "running"}


# ------------------------------------------------------------------ whose is it
#: How a company came to have an Item, as the owner note says it.
SOURCE_LABELS = {"Own": "made by them", "Ready-made": "imported from the Global Catalogue", "Package": "a package's own item"}


def owners_of(items):
	"""Whose each Item is: {item: [(company, source)]} from Company Item, for companies with
	their own catalogue. An Item with none is the platform's (the shared catalogue's)."""
	out = {}
	if not items:
		return out
	for r in frappe.get_all("Company Item", filters={"item": ["in", list(items)]}, fields=["item", "company", "source"],
			order_by="creation asc"):
		out.setdefault(r.item, []).append((r.company, r.source))
	return out


def platform_company():
	"""The company the site was set up for: it has no catalogue of its own and sees every Item."""
	return frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
		"Company", {OWN: 0} if _has(OWN) else {}, "name", order_by="creation asc")


@frappe.whitelist()
def item_owner(item):
	"""For the desk's Item and Product Bundle forms: whose Item this is, and whether it is Global."""
	if not item or not frappe.has_permission("Item", "read", item):
		return None
	system = item in system_items()
	return {"system": system, "platform": platform_company(),
		"owners": [{"company": c, "source": SOURCE_LABELS.get(s, s or "")} for c, s in owners_of([item]).get(item, [])],
		"global": bool(_global("Item") and frappe.db.get_value("Item", item, GLOBAL))}


# ------------------------------------------------------------------ guards for the editors
def check_item(item, user=None):
	"""Refuse an Item outside this user's company's catalogue."""
	allowed = allowed_items(user)
	if item and allowed is not None and item not in allowed:
		raise frappe.PermissionError(_("Item {0} is not in your catalogue.").format(item))


def check_editable(item, user=None):
	"""Refuse a change to a system Item by a company with its own catalogue: every company uses it."""
	if scoped_company(user) and item in system_items():
		frappe.throw(_("{0} is used by the app itself, so it cannot be changed.").format(item), title=_("System Item"))


def free_item_code(code, company=None):
	"""This code, or where an Item already has it (codes are site-wide, so it may be another
	company's) "<code> - <abbr>", numbered from 2 when that is taken too."""
	if not frappe.db.exists("Item", code):
		return code
	abbr = frappe.get_cached_value("Company", company, "abbr") if company else None
	suffix = f" - {abbr}" if abbr else ""
	free, n = code[:140 - len(suffix)] + suffix, 2
	while frappe.db.exists("Item", free):
		tail = f"{suffix} {n}"
		free, n = code[:140 - len(tail)] + tail, n + 1
	return free


def item_label(code, item_name):
	"""How an Item is shown: its name, with its code where that says more than the copy suffix."""
	name = item_name or code
	if code == name or (code.startswith(name + " - ") and len(code) - len(name) <= 12):
		return name
	return "{0} ({1})".format(name, code)


def bom_usable(bom_company, company):
	"""Whether a BOM of `bom_company` is one `company` may use: its own, for a company with its own
	catalogue; else any but another company's own catalogue's."""
	if owns_catalogue(company):
		return bom_company == company
	others = frappe.get_all("Company", filters={OWN: 1}, pluck="name") if _has(OWN) else []
	return bom_company not in others


def check_bom(bom, user=None):
	"""Refuse a BOM outside this user's company's catalogue: another company's, for a company with
	its own; a company's own catalogue's, for the rest (bom_filter)."""
	company = scoped_company(user)
	owner = frappe.db.get_value("BOM", bom, "company")
	others = [] if company else (frappe.get_all("Company", filters={OWN: 1}, pluck="name") if _has(OWN) else [])
	if (company and owner != company) or (not company and owner in others):
		raise frappe.PermissionError(_("BOM {0} is not your company's.").format(bom))


def page_context(context, company):
	"""What the catalogue setup body (templates/includes/catalogue_setup_body.html) needs, on the
	Onboarding page and on Items -> Add ready-made (www/a3solaportal/onboarding, catalogue-setup)."""
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.pending = setup_pending(company)
	context.running = (frappe.cache.get_value(PROGRESS_KEY.format(company)) or {}).get("state") == "running"
	context.first_name = (frappe.db.get_value("User", frappe.session.user, "first_name") or "").strip()
	context.company = company
	offer = preview()
	sizes = offer["package_sizes"]
	context.choices = [
		{"key": "items", "icon": "ic-box", "unit": "items", "title": "Ready-made items",
			"text": "Panels, inverters, meters and other parts, with their datasheets, so you don't have to type them in.",
			"count": offer["items"], "chips": ["{0} {1}".format(k["count"], k["label"]) for k in offer["item_kinds"]]},
		{"key": "bundles", "icon": "ic-stack", "unit": "bundles", "title": "Bundles",
			"text": "Sets of items sold together as one, such as an inverter with its accessories. Their items come with them.",
			"count": offer["bundles"], "chips": offer["bundle_names"]},
		{"key": "boms", "icon": "ic-clipboard", "unit": "BOMs", "title": "Bills of materials",
			"text": "The parts that go into a structure or an assembly, with their quantities. Their items come with them.",
			"count": offer["boms"], "chips": [n for n in offer["bom_names"] if n]},
		{"key": "packages", "icon": "ic-package", "unit": "packages", "title": "Solar packages",
			"text": "Complete systems ready to quote. They arrive as drafts: add your prices, then make each one Active.",
			"count": offer["packages"], "chips": ["{0:g} kW".format(k) for k in sizes[:6]] + (["+{0} more".format(len(sizes) - 6)] if len(sizes) > 6 else [])},
	]
	context.nothing_on_offer = not any(c["count"] for c in context.choices)
