# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Metadata-driven list and create pages for the portal's CRM/Operations doctypes.

Every menu item beyond Leads shows the same two views - a list and a create form - and
they differ only by which doctype they read. Rather than write forty near-identical
files, this module derives both from the doctype's own metadata: the list columns are
the fields the doctype author chose for its list view, and the form fields are its
mandatory and list-view fields. A slug in `COLLECTIONS` is the only per-doctype config.

The create write path lives in `a3_sola.api.portal_crud`, which reuses `form_fields`
here as its allow-list, so the browser can only ever set fields this module renders.
"""

import os
import re

import frappe
from frappe import _
from frappe.model.base_document import get_controller
from frappe.utils import cint, flt

from a3_sola.api import assignments, installation_lead, portal_chain
from a3_sola.www.a3solaportal import fill_shell


# slug -> doctype and its labels. `singular` names the create page ("New consumer").
# title/subtitle/icon mirror the sidebar so the page and the menu never disagree.
COLLECTIONS = {
	# The installation site and the permanent address - asked for only when it is not the
	# installation site (its show-when rule) - are not mandatory, so would not be picked up
	# on their own.
	# Its create form is laid out in four columns under the desk form's sections (form_sections).
	# `all_fields`: the create form asks for everything the edit form does, so nothing has to
	# be added by editing the customer straight after creating it.
	"consumers": {"doctype": "Solar Consumer", "title": "Customer", "singular": "customer", "subtitle": "Homes and businesses", "icon": "user", "list_sub": "consumer_number",
	              "form_columns": 4, "all_fields": True,
	              "form_extra": ["lead_mobile_no", "date_of_birth", "gender", "site_address_line1", "site_address_line2", "site_city", "site_state", "site_district",
	                             "site_pincode", "permanent_address_line1", "permanent_address_line2", "permanent_city",
	                             "permanent_state", "permanent_district", "permanent_pincode",
	                             # Read from the KSEB bill (api/kseb_bill.py), so on the form to be filled in.
	                             "discom_section", "tariff_category", "connection_type", "connected_load_watts",
	                             "avg_consumption_units", "avg_bill_amount", "billing_frequency"],
	              # The create page starts with the documents read into it (api/portal_attachments.READERS):
	              # a tile each - its type, icon and what it fills - and the form shows once one is
	              # added, or the person chooses to type the details in (portal_attachments.html).
	              "autofill": (("KSEB Bill", "bolt", "consumer number, connection, tariff, load and site address"),
	                           ("Aadhaar Front", "user", "name, date of birth and gender"),
	                           ("Aadhaar Back", "pin", "permanent address"),
	                           ("Bank Proof", "bank", "bank, branch, IFSC and account number"))},
	# The Solar Design Proposal page: a proposal is made from a design estimate's builder (its
	# Proposal tab), so New opens step one of a design estimate, and a proposal is edited in that
	# builder (edit_route). The list adds the estimates not yet made into a proposal (proposals/index).
	"proposals": {"doctype": "Solar Proposal", "title": "Solar Design Proposal", "singular": "design proposal", "subtitle": "Design and offer", "icon": "doc",
	              # By the package quoted on any of its estimates: kW, DCR, grid type (_package_filters).
	              "package_filters": ("Solar Proposal Estimate", "parent"),
	              "new_route": "/a3solaportal/design-estimates/new", "search_hint": "Search by customer name, proposal or lead ID",
	              # Its columns are laid out by the proposal: the mobile under the name, then the
	              # proposal, the consumer and the quotation made from it, a line or more each.
	              "list_columns": "a3_sola.api.portal_proposal.list_columns",
	              # A WhatsApp button on each row: the proposal page's own message and link to the
	              # customer (api/portal_share); the value is the record's PDF route, behind the login.
	              "list_whatsapp": "/api/method/a3_sola.api.portal_proposal.pdf?name="},
	# An ERPNext Quotation. Its list is metadata-driven like the rest; its create and
	# detail pages are the pricing builder (www/a3solaportal/quotations).
	"quotations": {"doctype": "Quotation", "title": "Quotation", "singular": "quotation", "subtitle": "Priced offer", "icon": "calc",
	               "package_filters": ("Quotation", "name")},
	# An ERPNext Sales Order. Created from a quotation by ERPNext's own mapping, so the
	# items and taxes arrive intact; the portal only ever reads and edits the draft.
	# ERPNext refuses an order without a delivery date though its field is not marked so.
	"sales-orders": {"doctype": "Sales Order", "title": "Sales Order", "singular": "sales order", "subtitle": "Confirmed orders", "icon": "cart",
		"list_filters": ["customer", "delivery_status", "billing_status"], "date_filter": "transaction_date",
		"required": ("delivery_date",),
		# A week from today, on a working day; the person may change it, but not to a weekend.
		"defaults": {"delivery_date": "a3_sola.overrides.sales_order.default_delivery_date"},
		"no_weekend": ("delivery_date",)},
	# The design estimate's own pages are the steps of a Solar Design Proposal (see "proposals");
	# its list page sends the person to the proposals.
	"design-estimates": {"doctype": "Solar Design Estimate", "title": "Design Proposal", "singular": "design proposal", "subtitle": "System sizing", "icon": "pen",
	                     "list_filters": ["solar_consumer"], "search_hint": "Search by customer name, estimate, lead or site survey ID",
	                     "list_edit": True},
	# `edit_after_create`: the create form asks only the few fields a record needs to exist,
	# so once it does, the person goes straight on to its full edit form.
	"site-surveys": {"doctype": "Site Survey", "title": "Site Survey", "singular": "site survey", "subtitle": "Roof and load", "icon": "pin",
	                 "edit_after_create": True},
	# `form_extra` names fields the create form must render beyond the mandatory ones:
	# the manual result and the reason that goes with it are the point of this form,
	# and neither is mandatory, so neither would be picked up on its own.
	"subsidy-eligibility": {"doctype": "Subsidy Eligibility Check", "title": "Subsidy Eligibility Check", "singular": "eligibility check", "subtitle": "PM Surya Ghar", "icon": "check",
	                        "form_extra": ["result_override", "grid_balance_available", "ineligible_reason"]},
	# Priced extras and concessions on a lead or consumer. Each is a header plus a table of
	# rows: `item_table` names the table the portal edits in place, and `row_amount` tells
	# the page how a row's amount is reached, mirroring the controller, so the running total
	# on screen is the one validate() will save.
	"additional-structures": {"doctype": "Additional Structure", "title": "Additional Structure", "singular": "additional structure",
	                          "subtitle": "Extra mounting work", "icon": "box", "item_table": "items", "row_amount": "qty*rate",
	                          "form_extra": ["solar_design_estimate", "remarks"]},
	"additional-cables": {"doctype": "Additional Cable", "title": "Additional Cable", "singular": "additional cable",
	                      "subtitle": "Extra cable runs", "icon": "bolt", "item_table": "items", "row_amount": "length*rate",
	                      "form_extra": ["solar_design_estimate", "remarks"]},
	"special-discounts": {"doctype": "Special Discount", "title": "Special Discount", "singular": "special discount",
	                      "subtitle": "Approved concessions", "icon": "refund", "item_table": "items", "row_amount": "discount",
	                      "form_extra": ["solar_design_estimate", "approved_by", "reason"]},
	# ---------------------------------------------------- Solar Operations
	"installations": {"doctype": "Solar Installation", "title": "Solar Installation", "singular": "installation", "subtitle": "The project itself", "icon": "wrench"},
	# The procurement tasks' material lists are a rows grid, each on the task that buys it.
	# Shown as "Task": its doctype keeps its name (ERPNext has a "Task" of its own).
	"installation-tasks": {"doctype": "Installation Task", "title": "Task", "singular": "task", "subtitle": "The thirty tasks", "icon": "checklist",
	                       "item_table_by": ("task_code", {"SPROC": "structure_materials", "PROC": "materials"}), "item_total": False},
	"fee-payments": {"doctype": "Statutory Fee Payment", "title": "Statutory Fee Payment", "singular": "fee payment", "subtitle": "Form 1, Form 2, meter", "icon": "cash"},
	"portal-applications": {"doctype": "Portal Application", "title": "Portal Application", "singular": "portal application", "subtitle": "PM Surya Ghar, CEIG", "icon": "globe"},
	"loan-applications": {"doctype": "Loan Application", "title": "Loan Application", "singular": "loan application", "subtitle": "Financed projects", "icon": "bank"},
	"agreements": {"doctype": "Solar Agreement", "title": "Solar Agreement", "singular": "agreement", "subtitle": "Stamp paper and terms", "icon": "scroll"},
	"work-orders": {"doctype": "Installation Work Order", "title": "Installation Work Order", "singular": "work order", "subtitle": "Structure and install", "icon": "clipboard"},
	"purchase-orders": {"doctype": "Purchase Order", "title": "Purchase Order", "singular": "purchase order", "subtitle": "Material procurement", "icon": "box"},
	"delivery-notes": {"doctype": "Delivery Note", "title": "Delivery Note", "singular": "delivery note", "subtitle": "Material dispatch", "icon": "truck",
	                     # A note needs items: the blank form asks for these; ERPNext fills the rest (unit, warehouse).
	                     "item_table": "items", "item_columns": ("item_code", "qty", "rate", "amount"),
	                     "row_amount": "qty*rate", "item_total": False},
	"dispatch-notices": {"doctype": "Material Dispatch Notice", "title": "Material Dispatch Notice", "singular": "dispatch notice", "subtitle": "Serials to contractor", "icon": "package"},
	"document-packs": {"doctype": "Document Pack", "title": "Document Pack", "singular": "document pack", "subtitle": "Form 2, Form 3, handover", "icon": "stack"},
	"commissioning": {"doctype": "Commissioning Report", "title": "Commissioning Report", "singular": "commissioning report", "subtitle": "Handover reports", "icon": "bolt"},
	"installation-snags": {"doctype": "Installation Snag", "title": "Installation Snag", "singular": "snag", "subtitle": "Defects and rectification", "icon": "alert"},
	"customer-reviews": {"doctype": "Customer Review", "title": "Customer Review", "singular": "customer review", "subtitle": "Feedback and Google", "icon": "star"},
	"subsidy-claims": {"doctype": "Subsidy Claim", "title": "Subsidy Claim", "singular": "subsidy claim", "subtitle": "Request to disbursement", "icon": "wallet"},

	# --------------------------------------------- ERPNext stores and accounts
	# Standard ERPNext documents the operations team works in daily. The app puts its
	# own fields on each of these, which is what makes them part of a solar job
	# rather than generic stock movements.
	"material-requests": {"doctype": "Material Request", "title": "Material Request", "singular": "material request", "subtitle": "Procurement raised", "icon": "request",
	                     "item_table": "items", "item_columns": ("item_code", "qty", "warehouse"), "item_total": False},
	"purchase-receipts": {"doctype": "Purchase Receipt", "title": "Purchase Receipt", "singular": "purchase receipt", "subtitle": "Goods received", "icon": "inbox",
	                     "item_table": "items", "item_columns": ("item_code", "qty", "rate", "warehouse"),
	                     "row_amount": "qty*rate", "item_total": False},
	"stock-entries": {"doctype": "Stock Entry", "title": "Stock Entry", "singular": "stock entry", "subtitle": "Issued to site", "icon": "transfer",
	                     "item_table": "items", "item_columns": ("item_code", "qty", "s_warehouse", "t_warehouse"), "item_total": False},
	"serial-numbers": {"doctype": "Serial No", "title": "Serial No", "singular": "serial number", "subtitle": "Modules and inverters", "icon": "barcode"},
	"journal-entries": {"doctype": "Journal Entry", "title": "Journal Entry", "singular": "journal entry", "subtitle": "Accounting adjustments", "icon": "ledger",
	                     "item_table": "accounts", "item_columns": ("account", "debit_in_account_currency", "credit_in_account_currency"),
	                     "item_total": False},

	# ----------------------------------------------------- Solar Projects
	# What the portal calls a project is the Solar Installation - the job, as the desk keeps
	# it. `first_tab_first` puts every field of the desk form's first tab at the head of the
	# create form, so the references and identifiers are captured before anything else.
	"projects": {"doctype": "Solar Installation", "title": "Project", "singular": "project", "subtitle": "Delivery and service", "icon": "briefcase",
	             "first_tab_first": True},
	"billing-plans": {"doctype": "Solar Billing Plan", "title": "Solar Billing Plan", "singular": "billing plan", "subtitle": "Milestones to invoice", "icon": "calendar"},
	"sales-invoices": {"doctype": "Sales Invoice", "title": "Sales Invoice", "singular": "sales invoice", "subtitle": "Raised against milestones", "icon": "receipt"},
	# A supplier's bill for a job's material, entered on its Supplier Invoice task (api/supplier_bill).
	"purchase-invoices": {"doctype": "Purchase Invoice", "title": "Purchase Invoice", "singular": "purchase invoice", "subtitle": "Supplier bills", "icon": "receipt"},
	"accounts": {"doctype": "Account", "title": "Chart of Accounts", "singular": "account", "subtitle": "Ledger heads", "icon": "ledger", "read_only": True,
	             # An account opens the ledger lines posted to it; a group holds none of its own.
	             "row_link": "/a3solaportal/gl-entries?account=", "row_link_unless": "is_group"},
	"gl-entries": {"doctype": "GL Entry", "title": "General Ledger", "singular": "ledger entry", "subtitle": "Posted transactions", "icon": "ledger", "read_only": True, "columns": ("voucher_no", "account", "debit", "credit"), "voucher_links": True, "list_filters": ["account"]},
	"payment-entries": {"doctype": "Payment Entry", "title": "Payment Entry", "singular": "payment entry", "subtitle": "Money received", "icon": "wallet"},
	"om-contracts": {"doctype": "Solar OM Contract", "title": "Solar OM Contract", "singular": "O&M contract", "subtitle": "Service cover", "icon": "scroll"},
	"om-visits": {"doctype": "Solar OM Visit", "title": "Solar OM Visit", "singular": "O&M visit", "subtitle": "Scheduled maintenance", "icon": "pin"},
	"service-tickets": {"doctype": "Service Ticket", "title": "Service Ticket", "singular": "service ticket", "subtitle": "Faults and requests", "icon": "ticket"},
	"warranty-claims": {"doctype": "Solar Warranty Claim", "title": "Solar Warranty Claim", "singular": "warranty claim", "subtitle": "Against the supplier", "icon": "shield"},
	"generation-readings": {"doctype": "Generation Reading", "title": "Generation Reading", "singular": "generation reading", "subtitle": "Output vs guarantee", "icon": "gauge"},
	"reimbursements": {"doctype": "Expense Reimbursement", "title": "Reimbursement", "singular": "reimbursement", "subtitle": "Claims, approval, payment", "icon": "wallet"},
	"fee-recoveries": {"doctype": "Statutory Fee Recovery", "title": "Statutory Fee Recovery", "singular": "fee recovery", "subtitle": "Fees fronted, recovered", "icon": "refund"},
}

# Company is a tenant concern, set from the user's default rather than asked for.
AUTO_FIELDS = {"company"}
# Field types a plain form can capture. Attach, Table and the rest are handled by noting
# them, not by pretending to render them.
#: Selects that start blank on a create form, not at their first option: a question
#: only the customer can answer - whether they will take a loan - is asked, never assumed.
UNANSWERED_SELECTS = {"loan_required"}
#: Link fields whose create-form choices come from portal_fields.CHOICE_SOURCES (they need no record).
NEW_FORM_SOURCES = {("Solar Consumer", "dealer")}
INPUT_TYPES = {"Data", "Select", "Link", "Date", "Datetime", "Int", "Float", "Currency", "Percent", "Check", "Small Text", "Text", "Phone", "Attach Image"}
DISPLAY_TYPES = {"Data", "Select", "Link", "Date", "Datetime", "Int", "Float", "Currency", "Percent", "Check", "Small Text", "Phone"}
TEXTUAL = {"Data", "Select", "Link", "Small Text", "Phone"}
NUMERIC = {"Int", "Float", "Currency", "Percent", "Date", "Datetime"}

MAX_OPTIONAL_FORM = 6
MAX_LIST_COLUMNS = 6
LINK_CHOICE_LIMIT = 50


def get_collection(slug):
	cfg = COLLECTIONS.get(slug)
	if not cfg:
		frappe.throw(_("Unknown collection: {0}").format(slug), frappe.DoesNotExistError)
	return cfg


# ---------------------------------------------------------------- list rendering
def _list_columns(meta):
	cols = []
	hidden = partner_hidden(meta)
	for f in meta.fields:
		if len(cols) >= MAX_LIST_COLUMNS:
			break
		if f.in_list_view and f.fieldtype in DISPLAY_TYPES and not f.hidden and f.fieldname not in hidden:
			cols.append(f)
	return cols


def _link_titles(doctype, names):
	"""name -> title for the records of `doctype` a page shows, in one query.

	A doctype with no title field - a survey, say - keeps its ids; they are what it is called.
	"""
	names = {n for n in names if n}
	if not names:
		return {}
	try:
		title_field = frappe.get_meta(doctype).title_field
	except Exception:
		return {}
	if not title_field or title_field == "name":
		return {}
	rows = frappe.get_all(doctype, filters={"name": ("in", list(names))}, fields=["name", title_field], limit_page_length=0)
	return {r["name"]: r.get(title_field) or r["name"] for r in rows}


def _link_images(doctype, names):
	"""name -> picture URL for the records of `doctype` a page shows, in one query.

	Read from the doctype's own `image_field` - a consumer's photograph, a lead's image -
	so a survey or an estimate listed under a person shows the same face their page does.
	"""
	names = {n for n in names if n}
	if not names:
		return {}
	try:
		image_field = frappe.get_meta(doctype).get("image_field")
	except Exception:
		return {}
	if not image_field:
		return {}
	rows = frappe.get_all(doctype, filters={"name": ("in", list(names))}, fields=["name", image_field], limit_page_length=0)
	return {r["name"]: r.get(image_field) or "" for r in rows}


def _is_status(df):
	"""A status column - `status`, or one named after it, such as `kyc_status` - which the
	list aligns differently from every other column."""
	return df.fieldname == "status" or df.fieldname.endswith("_status")


def initials(text):
	"""Up to two initials for an avatar, from the first two words of a name.

	A record with no picture still needs something recognisable in the list, and the
	first letters of the name are what a person scans for.
	"""
	words = [w for w in (text or "").replace("-", " ").split() if w[:1].isalnum()]
	return "".join(w[0] for w in words[:2]).upper() or "?"


def _format(value, fieldtype):
	if value in (None, ""):
		return "—"
	if fieldtype == "Check":
		return "Yes" if int(value or 0) else "No"
	if fieldtype == "Date":
		return frappe.utils.format_date(value, "medium")
	if fieldtype == "Datetime":
		return frappe.utils.format_datetime(value, "medium")
	if fieldtype == "Currency":
		return frappe.utils.fmt_money(value)
	if fieldtype == "Percent":
		return "{0}%".format(frappe.utils.flt(value, 1))
	if fieldtype == "Float":
		return frappe.utils.flt(value, 2)
	return value


def _names_like(doctype, like, limit=200):
	"""The records of `doctype` whose name, title or search fields match, read with the
	caller's own permissions. For a Lead, its person's name and its company's."""
	meta = frappe.get_meta(doctype)
	fields = [meta.title_field] + [f.strip() for f in (meta.search_fields or "").split(",")]
	if doctype == "Lead":
		fields += ["lead_name", "company_name"]
	fields = [f for f in dict.fromkeys(fields) if f and f != "name" and meta.get_field(f)
		and meta.get_field(f).fieldtype in ("Data", "Small Text", "Phone", "Select")]
	if not fields:
		return []
	try:
		return frappe.get_list(doctype, or_filters=[[f, "like", like] for f in fields], pluck="name", limit_page_length=limit)
	except frappe.PermissionError:
		return []


def list_context(context, slug):
	cfg = get_collection(slug)
	doctype = cfg["doctype"]
	meta = frappe.get_meta(doctype)
	# `columns`: a ledger lists what is read in it (voucher, debit, credit), not the desk's list view.
	columns = [meta.get_field(f) for f in cfg["columns"]] if cfg.get("columns") else _list_columns(meta)

	q = (frappe.form_dict.get("q") or "").strip()
	# A doctype that names an `image_field` gets a picture in its list; one that names a
	# `list_sub` field gets a second line under the record's name. Both are read from
	# metadata and config, so this stays one list page for every collection.
	image_field = meta.get("image_field") or None
	sub_field = cfg.get("list_sub")
	if sub_field and not meta.get_field(sub_field):
		sub_field = None
	# A doctype with no title of its own is listed under the person it is for, with its
	# id beneath - the way a survey or an estimate is spoken of.
	title_field = meta.title_field if meta.title_field and meta.title_field != "name" else None
	person = person_link(meta) if not title_field else None
	fieldnames = ["name"] + ([title_field] if title_field else []) + [c.fieldname for c in columns]
	fieldnames += [f for f in (image_field, sub_field, person.fieldname if person else None) if f]
	# de-duplicate while preserving order
	seen, fields = set(), []
	for fn in fieldnames:
		if fn not in seen:
			seen.add(fn)
			fields.append(fn)

	if cfg.get("voucher_links") and "voucher_type" not in seen:
		fields.append("voucher_type")
	if cfg.get("row_link_unless") and cfg["row_link_unless"] not in seen:
		fields.append(cfg["row_link_unless"])

	or_filters = None
	if q:
		like = f"%{q}%"
		# The title (a sales order's customer name) is searched too, though it is no column.
		searchable = ["name"] + ([title_field] if title_field else []) + [c.fieldname for c in columns if c.fieldtype in TEXTUAL]
		or_filters = [[fn, "like", like] for fn in dict.fromkeys(searchable)]
		# A linked record is searched by its name as well as its id: "Shiju" finds the
		# estimates of the consumer Mr Shiju, not only those whose ids contain it.
		for df in [c for c in columns if c.fieldtype == "Link"] + ([person] if person else []):
			matches = _names_like(df.options, like)
			if matches:
				or_filters.append([df.fieldname, "in", matches])

	# Narrowed to one linked record - the consumer, say - or one value of a Select - a
	# delivery status - chosen from the list's filter.
	filters, list_filters = {}, []
	for fieldname in cfg.get("list_filters") or []:
		df = meta.get_field(fieldname)
		if not df or df.fieldtype not in ("Link", "Select"):
			continue
		chosen = (frappe.form_dict.get(fieldname) or "").strip()
		if chosen:
			filters[fieldname] = chosen
		choices = link_choices(df.options) if df.fieldtype == "Link" else [
			{"value": o, "label": _(o)} for o in (df.options or "").split("\n") if o]
		list_filters.append({"fieldname": fieldname, "label": _(df.label), "value": chosen, "choices": choices})

	# `date_filter`: the record's date within a period - this month, last year - as Frappe's
	# Timespan filter reads it.
	date_chosen = {}
	if cfg.get("date_filter"):
		period = (frappe.form_dict.get("period") or "").strip()
		date_from, date_to = _date_arg("from_date"), _date_arg("to_date")
		if period == "custom":
			# Either end may be left open: from a date on, or up to one.
			if date_from or date_to:
				filters[cfg["date_filter"]] = (["between", [date_from, date_to]] if date_from and date_to
					else [">=", date_from] if date_from else ["<=", date_to])
			date_chosen.update({k: v for k, v in (("period", period), ("from_date", date_from), ("to_date", date_to)) if v})
		elif period in DATE_PERIODS:
			filters[cfg["date_filter"]] = ["Timespan", period]
			date_chosen["period"] = period
		list_filters.append({"fieldname": "period", "label": _("Date"), "all_label": _("Any date"),
			"value": date_chosen.get("period", ""), "range": {"from": date_from, "to": date_to},
			"choices": [{"value": k, "label": _(v)} for k, v in DATE_PERIODS.items()] + [{"value": "custom", "label": _("Custom range")}]})

	package_chosen = {}
	if cfg.get("package_filters"):
		names, package_chosen = _package_filters(list_filters, *cfg["package_filters"])
		if names is not None:
			filters["name"] = ("in", names or [""])

	# A cancelled document has been withdrawn or replaced by its amendment (the proposal's
	# "-1"), so the list shows what stands; the cancelled one still opens from its link.
	if meta.is_submittable:
		filters["docstatus"] = ["<", 2]
	# `list_edit`: an Edit column, linking each record the person may still change to where
	# it is edited - a draft, for a submittable doctype, as the record's own Edit button.
	list_edit = bool(cfg.get("list_edit")) and frappe.has_permission(doctype, "write")
	if list_edit and meta.is_submittable and "docstatus" not in fields:
		fields.append("docstatus")
	# A page of LIST_PAGE_SIZE at a time, newest change first; ?page= moves through them.
	total_count = frappe.get_list(doctype, fields=["count(name) as n"], filters=filters, or_filters=or_filters,
		order_by=None, as_list=True)[0][0] or 0
	pages = max(1, -(-total_count // LIST_PAGE_SIZE))
	page = min(max(frappe.utils.cint(frappe.form_dict.get("page")) or 1, 1), pages)
	records = frappe.get_list(
		doctype, fields=fields, filters=filters, or_filters=or_filters,
		order_by="modified desc", limit_start=(page - 1) * LIST_PAGE_SIZE, limit_page_length=LIST_PAGE_SIZE,
	)
	list_whatsapp = cfg.get("list_whatsapp")
	# `list_columns`: a list that lays out its own columns - more than one line to a cell, or a
	# record that only links to this one - names a function given the page's records. It returns
	# the headers of its columns and, by record, the line under the name and the cells.
	layout = frappe.get_attr(cfg["list_columns"])(records) if cfg.get("list_columns") else None

	# Every linked record on the page, named: one query per linked doctype, not one per cell.
	link_columns = [c for c in columns if c.fieldtype == "Link"] + ([person] if person else [])
	titles = {}
	for df in link_columns:
		titles.setdefault(df.options, {}).update(
			_link_titles(df.options, {rec.get(df.fieldname) for rec in records})
		)

	# A record named after a person wears that person's picture, as the Consumer list does.
	images = _link_images(person.options, {rec.get(person.fieldname) for rec in records}) if person else {}

	# The person column says what the primary cell already says, so it is not repeated.
	shown = [c for c in columns if c.fieldname != title_field and not (person and c.fieldname == person.fieldname)]

	rows = []
	for rec in records:
		cells = []
		# primary cell: the record's title, else who it is for, else its id - linked to it
		name = rec.get("name")
		primary_text = (rec.get(title_field) if title_field else None) or (
			titles.get(person.options, {}).get(rec.get(person.fieldname)) if person and rec.get(person.fieldname) else None
		) or name
		cells.append({
			"text": primary_text, "primary": True, "num": False, "badge": False,
			"route": (cfg["row_link"] + frappe.utils.quote(name)) if cfg.get("row_link") and not rec.get(cfg.get("row_link_unless"))
				else record_route(slug, name) if has_detail(slug) else "",  # never to the desk
			"image": ((rec.get(image_field) or "") if image_field else "")
				or (images.get(rec.get(person.fieldname)) or "" if person else ""),
			"initials": initials(primary_text),
			"sub": layout[1][name]["sub"] if layout else
				((rec.get(sub_field) or "") if sub_field else "") or (name if primary_text != name else ""),
		})
		if layout:
			cells.extend(layout[1][name]["cells"])
		for c in ([] if layout else shown):
			value = rec.get(c.fieldname)
			if c.fieldtype == "Link" and value:
				text = titles.get(c.options, {}).get(value) or value
			else:
				text = _format(value, c.fieldtype)
			cells.append({
				"text": text,
				"primary": False,
				"num": c.fieldtype in NUMERIC,
				"status": _is_status(c),
				"badge": c.fieldtype == "Select" and value not in (None, ""),
				# A ledger line's voucher opens the document that posted it, where the portal has a page for it.
				"route": voucher_route(rec) if cfg.get("voucher_links") and c.fieldname == "voucher_no" else None,
			})
		if list_edit:
			editable = not meta.is_submittable or frappe.utils.cint(rec.get("docstatus")) == 0
			cells.append({"text": _("Edit") if editable else "—", "edit": editable, "primary": False, "num": False,
				"status": False, "badge": False, "route": edit_route(slug, name) if editable else None})
		if list_whatsapp:
			cells.append({"text": "", **_row_whatsapp(doctype, name, list_whatsapp), "primary": False, "num": False,
				"status": False, "badge": False, "route": None})
		if slug in PDF_SLUGS:
			cells.append({"text": "", "pdf": "/api/method/a3_sola.api.portal_print.pdf?doctype={0}&name={1}".format(
				frappe.utils.quote(doctype), frappe.utils.quote(name)), "primary": False, "num": False, "status": False,
				"badge": False, "route": None})
		rows.append({"cells": cells})

	# headers, matching the cell order above (primary first, then the columns shown)
	headers = [{"label": _("Name"), "num": False, "status": False}]
	if layout:
		headers.extend(layout[0])
	for c in ([] if layout else shown):
		headers.append({"label": c.label, "num": c.fieldtype in NUMERIC, "status": _is_status(c)})
	if list_edit:
		headers.append({"label": _("Edit"), "num": False, "status": False})
	# The button says what it is, so its heading is there for a screen reader only.
	if list_whatsapp:
		headers.append({"label": _("WhatsApp"), "num": False, "status": False, "sr_only": True})
	if slug in PDF_SLUGS:
		headers.append({"label": _("PDF"), "num": False, "status": False, "sr_only": True})

	fill_shell(
		context,
		active_route=f"/a3solaportal/{slug}",
		page_title=cfg["title"],
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"}, {"label": cfg["title"]}],
	)
	context.collection = {**cfg, "slug": slug}
	context.headers = headers
	context.rows = rows
	context.total = len(rows)
	context.q = q
	context.list_filters = list_filters
	context.pager = _pager(slug, page, pages, total_count, len(rows), q, {**filters, **package_chosen, **date_chosen})
	context.filtered = bool(filters)
	# A list runs the full width of the page.
	context.main_wide = True
	return context


#: Records on one page of a list.
LIST_PAGE_SIZE = 20


def _date_arg(key):
	"""A YYYY-MM-DD date from the query string, or "" when absent or not a date."""
	value = (frappe.form_dict.get(key) or "").strip()
	try:
		return frappe.utils.getdate(value).isoformat() if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else ""
	except Exception:
		return ""


# Frappe Timespan values offered by a list's `date_filter`, in the order shown.
DATE_PERIODS = {
	"today": "Today", "this week": "This week", "this month": "This month", "last month": "Last month",
	"this quarter": "This quarter", "last quarter": "Last quarter", "this year": "This year", "last year": "Last year",
}


# (query param, Solar Package field, label, the "any" option)
PACKAGE_FILTERS = (
	("package", "name", "Package", "All packages"),
	("kw", "capacity_kw", "Capacity", "All kW"),
	("dcr", "is_dcr_compliant", "DCR", "DCR and non-DCR"),
	("system_type", "system_type", "System type", "All system types"),
)


def _package_filters(list_filters, source, record_field):
	"""Records narrowed by the Solar Package they quote: the package itself, its kW, DCR or not,
	and grid type. `source` is the doctype whose solar_package holds it and `record_field`
	names the record there ("parent" for a child table, "name" for the record itself). Adds the
	dropdowns to list_filters; returns the matching record names (None when nothing is chosen)
	and the choices, for the pager."""
	meta = frappe.get_meta("Solar Package")
	packages = frappe.get_list("Solar Package", limit_page_length=0, order_by="capacity_kw asc, name asc",
		fields=["name", "specification_code", "package_name", "capacity_kw", "is_dcr_compliant", "system_type"])

	def value(pkg, field):
		v = pkg.get(field)
		return f"{flt(v):g}" if field == "capacity_kw" else str(cint(v)) if field == "is_dcr_compliant" else (v or "")

	def select_options(field):
		return [{"value": o, "label": _(o)} for o in (meta.get_field(field).options or "").split("\n") if o]

	choices = {
		"name": [{"value": p.name, "label": p.specification_code or p.package_name or p.name} for p in packages],
		"capacity_kw": [{"value": v, "label": f"{v} kW"} for v in dict.fromkeys(value(p, "capacity_kw") for p in packages if flt(p.capacity_kw))],
		"is_dcr_compliant": [{"value": "1", "label": _("DCR")}, {"value": "0", "label": _("Non-DCR")}],
		"system_type": select_options("system_type"),
	}
	chosen = {}
	for param, field, label, all_label in PACKAGE_FILTERS:
		v = (frappe.form_dict.get(param) or "").strip()
		if v:
			chosen[param] = v
		list_filters.append({"fieldname": param, "label": _(label), "all_label": _(all_label), "value": v, "choices": choices[field]})
	if not chosen:
		return None, chosen
	fields = {param: field for param, field, *_rest in PACKAGE_FILTERS}
	matching = [p.name for p in packages if all(value(p, fields[k]) == v for k, v in chosen.items())]
	names = frappe.get_all(source, filters={"solar_package": ("in", matching)}, pluck=record_field,
		distinct=True) if matching else []
	return names, chosen


def _pager(slug, page, pages, total_count, shown, q, filters):
	"""The list's page links: {first, last, total, prev, next, pages: [{n, href, current} | None]} -
	the first, the last and two either side of this one, None for a gap. The search and the
	filter chosen go with every link."""
	from urllib.parse import urlencode

	keep = {k: v for k, v in (("q", q), *((f, v) for f, v in filters.items() if isinstance(v, str))) if v}

	def href(n):
		query = urlencode({**keep, **({"page": n} if n > 1 else {})})
		return "/a3solaportal/{0}{1}".format(slug, "?" + query if query else "")

	numbers = sorted({1, pages, *range(max(1, page - 2), min(pages, page + 2) + 1)})
	links, last = [], 0
	for n in numbers:
		if n - last > 1:
			links.append(None)
		links.append({"n": n, "href": href(n), "current": n == page})
		last = n
	first = (page - 1) * LIST_PAGE_SIZE + 1 if shown else 0
	return {"first": first, "last": first + shown - 1 if shown else 0, "total": total_count, "page": page, "pages": pages,
		"prev": href(page - 1) if page > 1 else None, "next": href(page + 1) if page < pages else None, "links": links}


def _row_whatsapp(doctype, name, pdf_route):
	"""A row's WhatsApp button: {whatsapp, whatsapp_pdf, whatsapp_file} - the chat to the
	customer prefilled as the record's page prefills it (its greeting and the customer's link to
	the PDF), and the PDF the click saves to drop into it, named for the customer. `whatsapp` is
	None while it may not go out, or with no number."""
	from a3_sola.api.portal_proposal import customer_file_name
	from a3_sola.api.portal_share import issued, share_links

	none = {"whatsapp": None}
	try:
		doc = frappe.get_doc(doctype, name)
		if not issued(doc):
			return none
		route = pdf_route + frappe.utils.quote(name)
		links = share_links(doc, route)
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"a3_sola: list WhatsApp link of {doctype} {name}")
		return none
	if not links.get("whatsapp_to"):
		return none
	return {"whatsapp": links["whatsapp"], "whatsapp_pdf": route + "&download=1&customer_file=1",
		"whatsapp_file": customer_file_name(doc)}


# ---------------------------------------------------------------- form rendering
def needs_prompt_name(meta):
	"""Whether the create form must ask the person for the record's id.

	`autoname: Prompt` in the doctype means Frappe expects a name from the caller - but
	only when nothing else supplies one. These doctypes each allocate their own series in
	their controller (SOL-CON-..., RENC-PROP-...), which Frappe runs precisely when no
	name was given. Asking for an id would therefore override the client's own numbering
	with whatever someone typed, so a controller with an `autoname` method is left to it.
	"""
	if (meta.autoname or "").lower() != "prompt":
		return False
	try:
		return not hasattr(get_controller(meta.name), "autoname")
	except Exception:
		return True


def show_when(df):
	"""A simple `depends_on` the portal form can act on, or "" when it cannot.

	Frappe's depends_on is arbitrary JavaScript. The portal evaluates only the one shape
	these forms use - `eval:doc.field=="value"` - and shows the field unconditionally for
	anything else, which errs towards a field being visible rather than silently missing.
	"""
	expr = (df.get("depends_on") or "").strip()
	match = re.match(r'^eval:doc\.([a-z0-9_]+)\s*==\s*["\'](.*)["\']$', expr)
	if not match:
		return ""
	return "{0}={1}".format(match.group(1), match.group(2))


#: Fields the portal never shows, by doctype: ERPNext sets them itself (an order's
#: currency and exchange rates come from the company, customer and price list), or they
#: are the office's business, kept in ERPNext (a task's cost).
STATIC_HIDDEN = {
	"Sales Order": {"currency", "conversion_rate", "plc_conversion_rate"},
	# The approval letter and the feasibility report go on the task's Attachments card.
	"Installation Task": {"cost", "cost_category", "cost_remarks", "approval_letter", "feasibility_report"},
	"Document Pack": {"task_cost"},
	# A customer's Contact is not asked for: ERPNext makes the primary contact with its Customer.
	# Nor the cancelled cheque and the bank check: the cheque is filed with the project's
	# documents (portal_tasks), and the check is the office's, in ERPNext.
	# Nor the External Identifiers (DISCOM ID, National Portal ID, SPIN): the desk keeps
	# them, and the loan and agreement records still fill and read them.
	"Solar Consumer": {"contact_person", "cancelled_cheque", "bank_details_verified", "bank_details_verified_by",
	                   "discom_id", "national_portal_consumer_id", "spin"},
}


def portal_hidden(doctype):
	"""The fields of `doctype` the portal does not show: the ones above, and those an admin
	has hidden on Administration > Page Layout (api/page_layout)."""
	from a3_sola.api import page_layout

	return set(STATIC_HIDDEN.get(doctype, ())) | page_layout.hidden_fields(doctype)


def partner_hidden(meta):
	"""The fields a partner - a dealer, a contractor - may not read on this doctype: those at a
	permission level his roles do not open (costs, contract values), and the portal's hidden
	ones. Empty for staff: their screens show what they always have."""
	from a3_sola.api.partner_scope import partner_kind

	kind = partner_kind()
	if not kind:
		return set()
	levels = set(meta.get_permlevel_access("read") or []) | {0}
	# A dealer's customers are all his (stamped on save), so their Dealer field says nothing.
	own = {"dealer"} if kind == "dealer" and meta.name == "Solar Consumer" else set()
	# A contractor sees no money at all - not even the customer's price.
	return {f.fieldname for f in meta.fields if (f.permlevel or 0) not in levels
		or (kind == "contractor" and f.fieldtype == "Currency")} | portal_hidden(meta.name) | own


def form_fields(meta, prefill=None, extra=()):
	"""The fields the create form renders, and the mandatory ones it cannot.

	Reused verbatim by the write endpoint as its allow-list, so the two never drift: a
	field the form does not render is a field the API refuses to set. `prefill` seeds the
	rendered values when the record is being created from another one.
	"""
	specs, unrenderable = [], []

	if needs_prompt_name(meta):
		# Prompt naming means the caller supplies the record's own id.
		specs.append({
			"fieldname": "__name", "label": "Reference ID", "type": "Data",
			"reqd": True, "hint": "A unique identifier for this record.",
			"value": (prefill or {}).get("__name", ""),
		})

	optional = 0
	wanted = set(extra or ())
	hidden = portal_hidden(meta.name) | partner_hidden(meta)
	for f in meta.fields:
		if f.fieldname in AUTO_FIELDS or f.hidden or f.read_only or f.fieldname in hidden:
			continue
		reqd = bool(f.reqd) or f.fieldname in wanted
		is_file = is_portal_file(meta.name, f)
		if f.fieldtype not in INPUT_TYPES and not is_file:
			if reqd and f.fieldtype in ("Attach", "Attach Image", "Table", "Table MultiSelect", "Signature", "Geolocation"):
				unrenderable.append(f.label or f.fieldname)
			continue
		if not reqd and f.fieldtype != "Attach Image":
			if not f.in_list_view or optional >= MAX_OPTIONAL_FORM:
				continue
			optional += 1

		# A field named in `form_extra` is rendered but not demanded.
		spec = {
			"fieldname": f.fieldname, "label": f.label, "type": f.fieldtype,
			# The same show-when rule as on the edit form (edit_fields_for).
			"reqd": bool(f.reqd),
			"show_when": PORTAL_SHOW_WHEN.get(meta.name, {}).get(f.fieldname) or show_when_expr(f),
		}
		seed = (prefill or {}).get(f.fieldname)
		spec["value"] = "" if seed is None else seed
		# A date the doctype starts at today ("Today", "now") starts there on the form too: the
		# eligibility check's date, the day it is made.
		if seed in (None, "") and f.fieldtype in ("Date", "Datetime") and (f.default or "").lower() in ("today", "now"):
			now = frappe.utils.now_datetime()
			spec["value"] = now.strftime("%Y-%m-%d") if f.fieldtype == "Date" else now.strftime("%Y-%m-%dT%H:%M")
		if f.fieldtype == "Attach Image":
			spec["input"] = "image"
		elif is_file:
			spec["input"] = "file"
			spec["file_name"] = str(spec["value"]).rsplit("/", 1)[-1] if spec["value"] else ""
		if f.fieldtype == "Select":
			opts = [o for o in (f.options or "").split("\n")]
			spec["options"] = opts
			# A mandatory Select has to start somewhere, so it falls back to the first real
			# option. An optional one must not: its blank means "not answered", and
			# pre-selecting an option answers it on the person's behalf.
			# Unless only the person can answer it (UNANSWERED_SELECTS): then it starts blank.
			fallback = next((o for o in opts if o), "") if f.reqd and f.fieldname not in UNANSWERED_SELECTS else ""
			spec["default"] = seed or f.default or fallback
		elif f.fieldtype == "Link":
			spec["link_doctype"] = f.options
			if not seed:
				seed = default_for(f)
				if seed:
					spec["value"] = seed
			rule = DEPENDENT_LINKS.get(f.fieldname)
			spec["depends_field"] = rule[1] if rule else ""
			spec["depends_also"] = ",".join(DEPENDENT_ALSO.get(f.fieldname, ()))
			# The choices a field draws from elsewhere where the record is not needed (a dealer).
			source = CHOICE_SOURCES.get((meta.name, f.fieldname)) if (meta.name, f.fieldname) in NEW_FORM_SOURCES else None
			choices = frappe.get_attr(source)(None) if source else link_choices(f.options, filters=link_filters(f, frappe._dict(prefill or {})))
			if seed and not any(c["value"] == seed for c in choices):
				choices.insert(0, {"value": seed, "label": link_title(f.options, seed)})
			spec["choices"] = choices
		specs.append(spec)

	return specs, unrenderable


def first_tab_fieldnames(meta):
	"""Every field before the doctype's first Tab Break - the desk form's opening tab."""
	names = []
	for df in meta.fields:
		if df.fieldtype == "Tab Break":
			break
		names.append(df.fieldname)
	return names


def form_extra(cfg, meta):
	"""The fields a collection's create form renders beyond the mandatory ones.

	The first tab's fields lead the doctype's field order, so naming them here is enough to
	render them first. `form_fields` still skips the read-only and hidden ones among them.
	"""
	extra = list(cfg.get("form_extra") or ())
	if cfg.get("all_fields"):
		# Every field the form can take; `form_fields` drops the hidden and read-only ones, as
		# `edit_fields_for` does on the edit form.
		extra += [df.fieldname for df in meta.fields if df.fieldtype in INPUT_TYPES or is_portal_file(meta.name, df)]
	if cfg.get("first_tab_first"):
		extra += first_tab_fieldnames(meta)
	# Fields left to the edit form (`create_skip`), unless the doctype demands them.
	skip = set(cfg.get("create_skip") or ())
	return [f for f in extra if f not in skip or (meta.get_field(f) and meta.get_field(f).reqd)]


def task_source(slug, installation, task_code):
	"""What a task's document starts with when it is created from the project board, or None.

	The values the desk's Task button opens a new document with (`tasks.open_task`): the job,
	its consumer, the task code and the kind of document the task needs. Only for this
	collection's doctype, and only while the task has no document yet; the job is read with
	the caller's own permissions.
	"""
	from a3_sola.api import tasks

	if not (installation and task_code and frappe.db.exists("Solar Installation", installation)):
		return None
	target = tasks.open_task(installation, task_code, create_draft=0)
	if target.get("name") or target.get("doctype") != get_collection(slug)["doctype"]:
		return None
	values = {k: v for k, v in (target.get("route_options") or {}).items() if v not in (None, "")}
	# Who applied starts as the one filling the task in - the person who completes it - not
	# whoever it is assigned to; it can still be changed on the form.
	meta = frappe.get_meta(target["doctype"])
	if meta.has_field("applied_by") and not values.get("applied_by"):
		values["applied_by"] = frappe.session.user
	return values


#: What a task's document is opened with that makes it that task's: the job, the task code
#: and the kind of document the task needs. Fixed on the task's create form - carried, shown
#: as context, never edited - while the rest of its values (a loan's lender) can be changed.
TASK_FIXED = (
	"solar_installation", "solar_consumer", "company", "task_code",
	"fee_type", "pack_type", "application_type", "work_order_kind", "work_order_type",
	# Who it is with is the task's people, set in its Assigned to strip; the document takes
	# the lead of them.
	"assigned_to",
	# A task's document is named for its task.
	"task_name",
)


#: Tasks whose create form asks only for these fields, by task code; the rest of the
#: document is filled in later, on its edit form. Registering on the PM Surya Ghar portal
#: is its number, date and who applied - the approval comes afterwards.
TASK_FORM_FIELDS = {
	"NPA": ("application_number", "application_date", "applied_by"),
	# Buying the stamp paper: bought or not, what it cost, whether it is claimed back - the
	# rest of the agreement comes later.
	"STMP": ("stamp_paper_status", "stamp_paper_value", "claim_reimbursement", "stamp_paper_remarks"),
	# Paying the Form 1 application fee: paid or not, the day it was paid, who paid it
	# (TASK_FORM_CHOICES), a remark - the amount is the fee schedule's, and the receipt goes on
	# the task's Documents.
	"F1PAY": ("payment_completed", "payment_date", "paid_by", "remarks"),
}

#: Fields a task's create form asks as one choice that sets several fields, by task code:
#: {code: {field: ((label, {field: value}), ...)}}. A choice that raises a reimbursement
#: (it sets a REIMBURSEMENT_FIELDS field) is offered only where the task allows one.
TASK_FORM_CHOICES = {
	# The company's payment made from someone's own pocket is "I paid", claimed back as the
	# stamp paper is; the customer recovery is the company's either way.
	"F1PAY": {"paid_by": (
		("Company", {"paid_by": "Company on Behalf of Customer", "claim_reimbursement": 0}),
		("Customer", {"paid_by": "Customer Directly", "claim_reimbursement": 0}),
		("I paid - Claim Reimbursement", {"paid_by": "Company on Behalf of Customer", "claim_reimbursement": 1}),
	)},
}

#: Select fields a task's create form asks as a single tick box, by task code:
#: {code: {field: (label, value when ticked, value when not)}}.
TASK_FORM_CHECKS = {
	"STMP": {"stamp_paper_status": ("Stamp paper purchased", "Purchased", "Not Purchased")},
}

#: A task form field shown only where the task allows a reimbursement.
REIMBURSEMENT_FIELDS = {"claim_reimbursement"}

#: Show-when rules on a task's create form, by task code: {code: {field: rule}}.
TASK_FORM_SHOW_WHEN = {
	# Claimed back only once it is bought.
	"STMP": {"claim_reimbursement": "stamp_paper_status"},
	"F1PAY": {"payment_date": "payment_completed", "paid_by": "payment_completed"},
}


#: Tasks whose own form asks about a reimbursement (the stamp paper's "I paid" box), so
#: their create form needs no Claim reimbursement button.
CLAIM_IN_FORM = {"STMP", "F1PAY"}


def tasks_code_for(doc):
	from a3_sola.api.tasks import code_for

	return code_for(doc)


def task_claim(installation, task_code):
	"""What a task's reimbursement button needs, or None when there is no task: the claim the
	person has already raised for it (not rejected), to view - and edit while it waits for
	approval, on its page - else what a new claim is raised against."""
	if not (installation and task_code):
		return None
	name = frappe.db.get_value(
		"Installation Stage Log", {"parent": installation, "parenttype": "Solar Installation", "stage_code": task_code},
		"stage_name",
	)
	if not name:
		return None
	existing = frappe.db.get_value(
		"Expense Reimbursement",
		{"solar_installation": installation, "task_code": task_code, "claimant": frappe.session.user,
		 "status": ("!=", "Rejected")},
		["name", "status"], as_dict=True, order_by="creation desc",
	)
	# A claim already raised is always there to view; a new one only where the task allows it.
	if not existing and not reimbursable(installation, task_code):
		return None
	return {
		"installation": installation, "task": task_code, "task_name": name,
		"existing": {**existing, "route": record_route("reimbursements", existing.name)} if existing else None,
	}


def reimbursable(installation, task_code):
	"""Whether the job's task template ticks Allow Reimbursement for this task."""
	template = frappe.db.get_value("Solar Installation", installation, "stage_template")
	if not template:
		return False
	# A plain query: get_all drops some template-row columns from its field list.
	rows = frappe.db.sql(
		"""select allow_reimbursement from `tabInstallation Stage Template Detail`
		where parent = %s and parenttype = 'Installation Stage Template' and stage_code = %s""",
		(template, task_code),
	)
	return bool(rows and rows[0][0])


def task_people(installation, task_code):
	"""Who a task is assigned to - its people on the job, the defaults from its position
	first - for the Assigned to strip on the task's own pages. None when there is no task."""
	from a3_sola.api.partner_scope import shown_name

	if not (installation and task_code):
		return None
	name = frappe.db.get_value(
		"Installation Stage Log", {"parent": installation, "parenttype": "Solar Installation", "stage_code": task_code},
		["stage_name", "default_assignee"], as_dict=True,
	)
	if not name:
		return None
	rows = frappe.get_all(
		"Installation Task Assignee", filters={"parent": installation, "parenttype": "Solar Installation", "stage_code": task_code},
		fields=["user", "full_name"], order_by="idx asc",
	)
	return {
		"installation": installation, "task": task_code, "task_name": name.stage_name,
		"position": name.default_assignee or "",
		"assignees": [{"user": r.user, "name": shown_name(r.user, r.full_name or r.user)} for r in rows],
		"can_assign": bool(frappe.has_permission("Solar Installation", "write", installation)),
	}


def task_missing(installation, task_code):
	"""What a task's document is still missing from the job, for its page to say, or None:
	Form 1's (and Forms 2 and 3's - the same) row 1 details the customer's record does not have
	yet (api/form1_print), with a link to fill them in."""
	form = {"FRM1": "Form 1", "FRM2": "Form 2", "KFORMS": "Form 3"}.get(task_code)
	if not form or not installation:
		return None
	from a3_sola.api import form1_print

	items = form1_print.missing(installation)
	if not items:
		return None
	consumer = frappe.db.get_value("Solar Installation", installation, "solar_consumer")
	return {
		"title": "{0} is missing the customer's details in row 1".format(form),
		"note": "Fill them on the customer's page, then view {0} again.".format(form),
		"items": items,
		"href": edit_route("consumers", consumer) if consumer else "",
		"label": "Fill in on the customer's page",
	}


def task_downloads(installation, task_code, document=None):
	"""What a task offers to download before or after its document exists: the stamp paper
	data the vendor writes the paper from (api/stamp_print.py); the structure material
	and material tasks' purchase lists, once the task is saved (api/purchase_list.py); KSEBL
	Forms 1, 2 and 3 with the customer's details, to view or download (api/form1_print.py,
	api/form2_print.py, api/form3_print.py)."""
	if task_code == "FRM1":
		from a3_sola.api import form1_print

		return [{"label": "View Form 1", "url": form1_print.url(installation), "icon": "eye"},
			{"label": "Download Form 1", "url": form1_print.url(installation, download=True)}]
	if task_code == "FRM2":
		from a3_sola.api import form2_print

		return [{"label": "View Form 2", "url": form2_print.url(installation), "icon": "eye"},
			{"label": "Download Form 2", "url": form2_print.url(installation, download=True)}]
	if task_code == "ACPT":
		# The consumer-vendor agreement (api/vendor_agreement_print) and, once the job has one, the
		# Bank Quotation - the full project proposal, as in the Loan Documents (api/loan_print.proposal).
		from a3_sola.api import loan_print, vendor_agreement_print

		links = [{"label": "View Vendor Agreement", "url": vendor_agreement_print.url(installation), "icon": "eye"},
			{"label": "Download Vendor Agreement", "url": vendor_agreement_print.url(installation, download=True)}]
		if loan_print.has_quotation(frappe.get_doc("Solar Installation", installation)):
			links += [{"label": "View Bank Quotation", "url": loan_print.proposal_url(installation)},
				{"label": "Download Bank Quotation", "url": loan_print.proposal_url(installation, download=True)}]
		return links
	if task_code == "KFORMS":
		# Each of the Form 3 papers the job prints, as its task row offers it: view, download.
		from a3_sola.api import portal_tasks

		prints = portal_tasks._prints(frappe._dict(stage_code="KFORMS"), installation)
		return [{"label": p["label"], "url": p["url"], **({"icon": "eye"} if i == 0 else {})}
			for links in prints.values() for i, p in enumerate(links)]
	if task_code == "STMP":
		from a3_sola.api import stamp_print

		return [{"label": "Download stamp paper data", "url": stamp_print.url(installation, document)}]
	if task_code in ("SPROC", "PROC") and document:
		from a3_sola.api import purchase_list

		return [{"label": "Download purchase list", "url": purchase_list.url(document, download=True)}]
	return []


def task_papers(installation, task_code, document=None):
	"""The task's papers the system makes, one entry each - its name and its View and Download
	links - for the task's Attachments card: the task's register documents printed live (named
	as the board's Documents panel names them), and its other downloads (task_downloads), the
	same paper once whichever way it is reached."""
	from a3_sola.api import portal_tasks

	papers = []

	def paper_for(url):
		base = _paper_url(url)
		return next((p for p in papers if base in (_paper_url(p.get("view")), _paper_url(p.get("download")))), None)

	try:
		panel = portal_tasks._panel(frappe.get_doc("Solar Installation", installation), task_code)["documents"]
	except Exception:
		panel = []
	for d in panel:
		if d.get("kind") == "Generated" and d.get("prints"):
			url = d["prints"][0]["url"]
			papers.append({"name": d["name"], "view": url, "download": url + ("&" if "?" in url else "?") + "download=1"})
	for link in task_downloads(installation, task_code, document):
		label = link["label"]
		for verb, key in (("View ", "view"), ("Download ", "download")):
			if label.startswith(verb):
				name = label[len(verb):]
				break
		else:
			name, key = label, "download"
		found = paper_for(link["url"])
		if found:
			found[key] = link["url"]
			continue
		name = name[:1].upper() + name[1:]
		same = next((p for p in papers if p["name"] == name), None)
		if same:
			same[key] = link["url"]
		else:
			papers.append({"name": name, key: link["url"]})
	return papers


def _paper_url(url):
	"""A paper's address without how it is asked for (download, signed): one paper, one URL."""
	if not url:
		return ""
	path, _, query = url.partition("?")
	keep = sorted(q for q in query.split("&") if q and q.split("=")[0] not in ("download", "signed"))
	return path + "?" + "&".join(keep)


#: Work-order tasks, by the kind of order each opens.
WORK_ORDER_KINDS = {"IWOS": "Structure", "IWOI": "Installation"}


def job_card(installation, task_code=None, order=None):
	"""The job a work order is for - customer, site, system, contractor, photographs - as its
	pages show it (templates/includes/portal_job_card.html); None for any other record."""
	is_order = order is not None and getattr(order, "doctype", None) == "Installation Work Order" and order.get("name")
	if not is_order and task_code not in WORK_ORDER_KINDS:
		return None
	from a3_sola.api import work_order_print

	kind = WORK_ORDER_KINDS.get(task_code) or (order.get("work_order_kind") if order else None)
	return work_order_print.job_context(installation, kind, work_order=order if is_order else None,
		contractor=order.get("solar_contractor") if order else None)


def task_form_groups(slug, values, first_label=None):
	"""The task's create form: the doctype's whole form, as its edit form lays it out, for a
	new document holding `values`, less the fixed fields - or only the task's own fields
	(TASK_FORM_FIELDS), in the order listed there. A section that applies to other tasks only (an Installation Task's,
	by code) is hidden by its rule in the browser. The first section is `first_label` (the
	task's name), else the collection's title."""
	doc = frappe.new_doc(get_collection(slug)["doctype"])
	doc.update(values)
	only = TASK_FORM_FIELDS.get(values.get("task_code"))
	groups = []
	for g in edit_fields_for(doc, first_label or get_collection(slug)["title"]):
		sections = [
			{**s, "fields": [
				f for f in s["fields"]
				if f["fieldname"] not in TASK_FIXED and (only is None or f["fieldname"] in only)
			]} for s in g["sections"]
		]
		if only:
			# The task's own order: Form 1 Payment's date sits under "Payment completed".
			for s in sections:
				s["fields"].sort(key=lambda f: only.index(f["fieldname"]))
		sections = [s for s in sections if s["fields"]]
		if sections:
			groups.append({**g, "sections": sections})
	for field, (label, on, _off) in TASK_FORM_CHECKS.get(values.get("task_code"), {}).items():
		for spec in (f for g in groups for s in g["sections"] for f in s["fields"] if f["fieldname"] == field):
			spec.update({"type": "Check", "label": label, "value": 1 if doc.get(field) == on else 0, "show_when": ""})
	can_claim = reimbursable(values.get("solar_installation"), values.get("task_code"))
	for field, choices in task_form_choices(values.get("task_code"), can_claim).items():
		for spec in (f for g in groups for s in g["sections"] for f in s["fields"] if f["fieldname"] == field):
			labels = [label for label, _set in choices]
			held = next((label for label, sets in choices if all(doc.get(k) == v for k, v in sets.items())), labels[0])
			spec.update({"type": "Select", "options": labels, "value": held, "default": held})
	if not can_claim:
		for g in groups:
			for s in g["sections"]:
				s["fields"] = [f for f in s["fields"] if f["fieldname"] not in REIMBURSEMENT_FIELDS]
	for field, rule in TASK_FORM_SHOW_WHEN.get(values.get("task_code"), {}).items():
		for spec in (f for g in groups for s in g["sections"] for f in s["fields"] if f["fieldname"] == field):
			spec["show_when"] = rule
	return doc, groups


def task_form_choices(task_code, can_claim):
	"""The task's TASK_FORM_CHOICES, less the reimbursement choice where it allows none."""
	return {
		field: tuple((label, sets) for label, sets in choices
			if can_claim or not any(sets.get(k) for k in REIMBURSEMENT_FIELDS))
		for field, choices in TASK_FORM_CHOICES.get(task_code, {}).items()
	}


def source_prefill(slug):
	"""(source doc, step, values) when the create page was reached from another record.

	The pairing must be one the chain declares, and the source is read with the caller's
	own permissions, so this cannot be used to read a record the person may not see. A task
	opened from the project board is the other way in: the job, with `task` naming the task.
	"""
	source_dt = (frappe.form_dict.get("source_dt") or "").strip()
	source_name = (frappe.form_dict.get("source") or "").strip()
	if not source_dt or not source_name:
		return None, None, {}
	if source_dt == "Solar Installation":
		values = task_source(slug, source_name, (frappe.form_dict.get("task") or "").strip())
		if values is None:
			return None, None, {}
		return frappe.get_doc("Solar Installation", source_name), None, values

	step = portal_chain.find_step(source_dt, slug)
	if not step:
		return None, None, {}
	if not frappe.db.exists(source_dt, source_name):
		return None, None, {}
	doc = frappe.get_doc(source_dt, source_name)
	doc.check_permission("read")
	values = portal_chain.mapped_values(step, doc)
	# A consumer or survey also takes what its lead knows, as it would once saved, so the
	# form shows it now rather than after the save.
	if step["doctype"] in ("Solar Consumer", "Site Survey") and (values.get("lead") or values.get("solar_consumer")):
		from a3_sola.api import record_links
		extra = record_links.prefill(step["doctype"], lead=values.get("lead"), solar_consumer=values.get("solar_consumer"))
		values = {**extra, **values}
	return doc, step, values


def new_context(context, slug):
	cfg = get_collection(slug)
	meta = frappe.get_meta(cfg["doctype"])
	source_doc, step, prefill = source_prefill(slug)
	for fieldname, method in (cfg.get("defaults") or {}).items():
		if not prefill.get(fieldname):
			prefill = {**prefill, fieldname: frappe.get_attr(method)()}
	fill_shell(
		context,
		active_route=f"/a3solaportal/{slug}",
		page_title="New " + cfg["singular"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": cfg["title"], "href": f"/a3solaportal/{slug}"},
			{"label": "New"},
		],
	)
	fields, unrenderable = form_fields(meta, prefill, form_extra(cfg, meta))
	for f in fields:
		if f["fieldname"] in cfg.get("required", ()):
			f["reqd"] = True
		if f["fieldname"] in cfg.get("no_weekend", ()):
			f["no_weekend"] = True
	# The record a create form is filled from is asked for first: the lead, then the consumer.
	first = ("lead", "solar_consumer")
	fields.sort(key=lambda f: first.index(f["fieldname"]) if f["fieldname"] in first else len(first))
	context.collection = {**cfg, "slug": slug}
	context.fields = fields
	# A collection that asks for columns gets its fields under the desk form's headings.
	context.sections = form_sections(meta, fields) if cfg.get("form_columns") else None
	context.item_table = item_table(slug, editable=True)
	context.unrenderable = [
		label for label in unrenderable
		if not context.item_table or label != context.item_table["label"]
	]
	context.create_from_hint = create_from_hint(slug)
	# Built by a mapper (a sales order from its quotation): the items it carries across are
	# shown as they will be, not typed, so the notice that they are wanted does not apply.
	context.source_items = None
	if step and step.get("via") and source_doc:
		from a3_sola.api.portal_chain import mapped_doc

		mapped = mapped_doc(step, source_doc)
		currency = mapped.get("currency") or "INR"
		context.source_items = {
			"rows": [{"item": r.item_name or r.item_code, "description": frappe.utils.strip_html(r.description or ""),
				"qty": frappe.utils.flt(r.qty), "rate": frappe.utils.fmt_money(r.rate, currency=currency),
				"amount": frappe.utils.fmt_money(r.amount, currency=currency)} for r in mapped.get("items") or []],
			"total": frappe.utils.fmt_money(mapped.get("grand_total") or mapped.get("total"), currency=currency),
		}
		items_label = _(meta.get_label("items"))
		context.unrenderable = [label for label in context.unrenderable if label != items_label]
	# Carried on the form so the write endpoint can apply the rest of the mapping and
	# record the new document back on the record it came from.
	context.source_dt = source_doc.doctype if source_doc else ""
	context.source_name = source_doc.name if source_doc else ""
	context.source_task = (frappe.form_dict.get("task") or "").strip() if context.source_dt == "Solar Installation" else ""
	if context.source_task:
		# A task's document is created on its whole form, as it is edited, so every detail
		# the task asks for is there - not just the mandatory ones.
		from a3_sola.api.stages import _get_stage

		# Named for its task (Form 1 Generation), not for the kind of document it makes.
		context.task_name = _get_stage(source_doc, context.source_task).stage_name
		context.record, context.groups = task_form_groups(slug, prefill, context.task_name)
		# What the job already knows for a blank field (the section's Assistant Engineer).
		apply_prefill(context.record, context.groups)
		context.task_form = True
		context.fixed = [(k, prefill[k]) for k in TASK_FIXED if prefill.get(k)]
		context.endpoint = "a3_sola.api.portal_crud.create_record"
		context.view_route = context.source_route
		context.title = "New " + cfg["singular"]
		context.task_papers = task_papers(source_doc.name, context.source_task)
		context.complete_task = True
		context.task_missing = task_missing(source_doc.name, context.source_task)
		if context.source_task not in CLAIM_IN_FORM:
			context.claim = task_claim(source_doc.name, context.source_task)
		context.task_people = task_people(source_doc.name, context.source_task)
		from a3_sola.api import form_validity

		context.form_validity = form_validity.banners(source_doc.name, context.source_task)
		context.job_card = job_card(source_doc, context.source_task, context.record)
		from a3_sola.api import structure_bom

		lists = structure_bom.MATERIAL_LISTS.get(context.source_task)
		if lists and not context.record.get(lists[0]):
			structure_bom.fill_materials(context.record)
		context.item_table = item_table(slug, context.record, editable=True)
		# Choosing another BOM on the form refills the list (portal_structure_bom.html).
		context.bom_follow = lists[1] if lists else None
	context.source_title = record_title(source_doc) if source_doc else ""
	context.source_route = (
		record_route(SLUG_OF_DOCTYPE[source_doc.doctype], source_doc.name)
		if source_doc and source_doc.doctype in SLUG_OF_DOCTYPE else ""
	)
	if source_doc and source_doc.doctype == "Lead":
		context.source_route = "/a3solaportal/leads/{0}".format(frappe.utils.quote(source_doc.name))
	if context.get("task_form"):
		context.page_title = context.page_meta_title = context.task_name
		context.crumbs = [
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": context.source_title, "href": context.source_route},
			{"label": context.task_name},
		]
	# The POST is an unsafe method on an authenticated session, so it needs a CSRF token.
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


# ================================================================ record view and edit
# A collection with a portal detail page opens its rows there instead of the desk. The
# page is built from the doctype's own form: each Tab Break is a card, each Section Break
# inside it a sub-heading, so the portal reads the way the ERPNext form does. The desk's
# automatic "Connections" and "Dashboard" tabs are not fields and never appear.
# Every collection has a portal detail page: a record you can open from the menu is a
# record you can read, and one you can edit while it is still a draft.
DETAIL_SLUGS = {
	"consumers", "site-surveys", "design-estimates", "subsidy-eligibility",
	"proposals", "quotations", "sales-orders", "installations",
	"installation-tasks", "fee-payments", "portal-applications", "loan-applications",
	"agreements", "work-orders", "purchase-orders", "delivery-notes",
	"dispatch-notices", "document-packs", "commissioning", "customer-reviews",
	"subsidy-claims", "projects", "billing-plans", "sales-invoices", "purchase-invoices",
	"payment-entries", "om-contracts", "om-visits", "service-tickets",
	"warranty-claims", "generation-readings", "reimbursements", "fee-recoveries", "installation-snags",
	"material-requests", "purchase-receipts", "stock-entries", "serial-numbers",
	"journal-entries", "additional-structures", "additional-cables", "special-discounts",
}

#: Record pages that offer View PDF and Export PDF (api/portal_print).
PDF_SLUGS = {"material-requests", "purchase-orders", "purchase-receipts", "delivery-notes", "stock-entries",
	"journal-entries", "sales-invoices", "purchase-invoices", "payment-entries"}

#: The documents a project's tasks are carried out in, by slug, as the board opens them.
#: Submitting one is what completes its task (tasks.sync_from_document). The purchase
#: order and delivery note are ERPNext's own forms and are worked in the desk.
TASK_SLUGS = {
	"installation-tasks", "fee-payments", "portal-applications", "loan-applications",
	"agreements", "work-orders", "dispatch-notices", "document-packs", "commissioning",
	"customer-reviews", "subsidy-claims",
}

#: The doctypes a project's tasks are done in, whose Assigned To is the task's lead person.
TASK_DOCTYPES_WITH_PEOPLE = {COLLECTIONS[s]["doctype"] for s in TASK_SLUGS}

#: Slugs whose record may be submitted from the portal: the sales order - submitting it is
#: the handoff into Operations, opening the Solar Installation, its document register and
#: its billing plan - and the task documents, so a task is completed where it is opened.
#: Not the agreement: its task is done when the stamp paper is bought, and submitting it is
#: executing the agreement, which needs its text generated first - a desk step. The CRM
#: steps before the order are submitted on the desk, as they always have been.
#: The subsidy eligibility check is completed here too: completed, it opens the design estimate.
SUBMIT_SLUGS = {"sales-orders", "subsidy-eligibility"} | (TASK_SLUGS - {"agreements"})

#: The submit button's words, by slug; "Submit" otherwise.
SUBMIT_LABELS = {"sales-orders": "Submit order", "installation-tasks": "Complete task", "subsidy-eligibility": "Complete check"}

#: Slugs whose detail and create pages are bespoke rather than metadata-driven, so the
#: generic `detail_context` is not what renders them. Quotations open in the pricing
#: builder; they still take part in the chain and in `SLUG_OF_DOCTYPE`.
BESPOKE_SLUGS = {"quotations"}

#: doctype -> slug, for the collections that have a portal detail page. Solar Installation
#: is listed twice - as "installations" and as "projects" - and opens as a project.
SLUG_OF_DOCTYPE = {COLLECTIONS[s]["doctype"]: s for s in DETAIL_SLUGS if s != "installations"}

# Snapshot tiles: records that link back to this one. (doctype, label, icon, tone).
RECORD_LINKS = {
	"consumers": [
		("Solar Proposal", "Proposals", "doc", "amber"),
		("Site Survey", "Site surveys", "pin", "sky"),
		("Solar Installation", "Installations", "wrench", "green"),
	],
	"proposals": [
		("Quotation", "Quotations", "doc", "sky"),
		("Solar Installation", "Installations", "wrench", "green"),
	],
	"design-estimates": [
		("Solar Proposal", "Proposals", "doc", "amber"),
		("Quotation", "Quotations", "doc", "sky"),
	],
	"site-surveys": [
		("Solar Design Estimate", "Design estimates", "pen", "amber"),
	],
	"subsidy-eligibility": [
		("Solar Proposal", "Proposals", "doc", "amber"),
		("Quotation", "Quotations", "calc", "sky"),
	],
	# No tile for the sales order a quotation became: ERPNext records that link on the
	# order's item rows, not on the order, and these tiles count a Link field. The chain's
	# next-step card finds it by the child row instead, and shows it there.
	"sales-orders": [
		("Solar Installation", "Installations", "wrench", "green"),
	],
}

SKIP_TABS = {"connections", "dashboard"}
MAX_GLANCE = 8


def has_detail(slug):
	return slug in DETAIL_SLUGS


def voucher_route(rec):
	slug = SLUG_OF_DOCTYPE.get(rec.get("voucher_type"))
	return record_route(slug, rec["voucher_no"]) if slug and rec.get("voucher_no") else None


def record_route(slug, name):
	return "/a3solaportal/{0}/{1}".format(slug, frappe.utils.quote(name))


def edit_route(slug, name):
	"""Where a record is edited: a design estimate in its builder, where the system and the
	prices live; a proposal at step one of the estimate it quotes, whose Proposal tab saves it
	again (api/portal_proposal.design_route_of); anything else in its edit form."""
	if slug == "proposals":
		from a3_sola.api.portal_proposal import design_route_of

		return design_route_of(name) or record_route(slug, name) + "/edit"
	return record_route(slug, name) + ("/design" if slug == "design-estimates" else "/edit")


#: What a SUBMITTED record may still be changed in from the portal, by doctype - fields the
#: doctype allows on submit. A project is submitted when it is created; its finance can
#: change later (a loan taken or dropped), and the tasks follow (stages.reapply_applicability).
EDITABLE_AFTER_SUBMIT = {
	"Solar Installation": (
		"is_financed", "lender", "lender_branch", "bank_ifsc_code", "bank_account_holder_name",
		"bank_account_no", "loan_sanction_no", "jan_samarth_id",
		# The job's people: its tasks are assigned to them by position.
		"project_manager", "site_engineer", "sales_coordinator",
		# Its contractors: work orders, the dispatch notice and the certificate go to them.
		"structure_contractor", "electrical_contractor",
		# Printed on KSEBL Form 2; the net meter also decides which tasks apply.
		"net_meter_mode",
	),
	# What the bank's covering letter and feasibility report print, corrected before a reprint.
	"Loan Application": (
		"consumer_name", "installation_address", "district", "state", "pincode", "place",
		"national_portal_application_id", "discom_consumer_id", "discom_id", "jan_samarth_id",
		"loan_sanction_no", "feasibility_status", "capacity_applied_kw", "capacity_installable_kw",
		"project_cost_all_inclusive",
	),
	# Submitted when it is filed on the portal; its answer comes weeks later. Approved here
	# completes its task (National Portal, CEIG) - tasks.sync_from_document.
	"Portal Application": (
		"application_status", "approval_number", "approval_date", "approval_attachment",
	),
}


def is_editable(doc):
	"""Whether the portal's edit form may be pointed at this record.

	Write permission is not the whole answer for a submittable doctype: a submitted
	Quotation or Sales Order is closed to `save`, so offering an Edit button on one would
	lead to a form that cannot be saved. A doctype that is not submittable sits at
	docstatus 0 for its whole life, so this is simply write permission for those.
	"""
	docstatus = frappe.utils.cint(doc.get("docstatus"))
	editable_state = docstatus == 0 or (docstatus == 1 and doc.doctype in EDITABLE_AFTER_SUBMIT)
	return bool(doc.has_permission("write")) and editable_state and not _partner_read_only(doc.doctype)


def _partner_read_only(doctype):
	"""A contractor works a project's tasks, but its details are the office's to change."""
	from a3_sola.api.partner_scope import is_partner

	return doctype == "Solar Installation" and is_partner()


def load_record(slug, name, permtype="read"):
	"""Load one record of the collection and check the caller may `permtype` it.

	Raises `DoesNotExistError` for an unknown name and `PermissionError` for a record the
	user may not see, which the website renderer turns into a 404 and a 403 page. Asking
	to write a submitted record is refused here rather than at `save`, so the person gets
	the reason instead of a validation error at the end of a form.
	"""
	doctype = get_collection(slug)["doctype"]
	name = (name or "").strip()
	if not name or not frappe.db.exists(doctype, name):
		raise frappe.DoesNotExistError(_("That record does not exist."))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission(permtype)
	if permtype == "write" and _partner_read_only(doctype):
		raise frappe.PermissionError(_("The project's details are changed by the office."))
	# A submitted record is closed, except the few fields its doctype lets change after
	# submit (EDITABLE_AFTER_SUBMIT) - the edit form then offers only those.
	docstatus = frappe.utils.cint(doc.get("docstatus"))
	if permtype == "write" and docstatus != 0 and not (docstatus == 1 and doctype in EDITABLE_AFTER_SUBMIT):
		frappe.throw(
			_("{0} has been submitted and can no longer be edited here.").format(name),
			frappe.PermissionError,
		)
	return doc


#: Who a record is for, in the order a person would name it: the consumer, else the lead,
#: else the customer. A record with no title of its own - a survey, an estimate, a check -
#: is shown under this name, the way the Lead and Consumer pages show theirs.
PERSON_DOCTYPES = ("Solar Consumer", "Lead", "Customer")


def person_link(meta):
	"""The Link field that names who the record is for, or None."""
	for doctype in PERSON_DOCTYPES:
		for df in meta.fields:
			if df.fieldtype == "Link" and df.options == doctype and not df.hidden:
				return df
	return None


def record_title(doc):
	"""What the record is called on the page: its title, else who it is for, else its id."""
	title_field = doc.meta.title_field
	title = doc.get(title_field) if title_field and title_field != "name" else None
	if not title:
		df = person_link(doc.meta)
		if df and doc.get(df.fieldname):
			title = link_title(df.options, doc.get(df.fieldname))
	return title or doc.name


def form_sections(meta, fields):
	"""The create form's fields as [{label, fields}], each under the heading it has on the
	ERPNext form - its section, or its tab when the section has none - in the form's order.
	A field the desk form does not place stays together with the others at the top, unheaded."""
	where = {}
	for g in form_groups(meta):
		for s in g["sections"]:
			for df in s["fields"]:
				where[df.fieldname] = s["label"] or g["label"]
	sections, by_label = [], {}
	for f in fields:
		label = where.get(f["fieldname"], "")
		if label not in by_label:
			by_label[label] = {"label": label, "fields": []}
			sections.append(by_label[label])
		by_label[label]["fields"].append(f)
	return sections


def form_groups(meta, first_label=None):
	"""The form's layout as [{key, label, sections: [{label, fields: [df]}]}].

	Fields before the first Tab Break form a group named `first_label`, or after the
	doctype; a Section Break without a label continues the section before it. Only fields a
	person can read are kept - no hidden fields, no child tables, no HTML blocks.
	"""
	groups, group, section = [], None, None
	unreadable = partner_hidden(meta)

	def new_group(label, key):
		g = {"key": key, "label": label, "sections": []}
		groups.append(g)
		return g

	for df in meta.fields:
		if df.fieldtype == "Tab Break":
			if (df.label or "").strip().lower() in SKIP_TABS:
				group, section = None, None
				continue
			group = new_group(df.label or "Details", frappe.scrub(df.label or df.fieldname))
			section = None
			continue
		# Opened on the form's first Section Break too, so that section keeps its heading.
		if group is None and df.fieldtype != "Column Break" and not groups:
			group = new_group(first_label or meta.name, "details")
		if group is None:
			continue  # inside a skipped tab
		if df.fieldtype == "Section Break":
			if df.label or section is None:
				section = {"label": df.label or "", "fields": [], "depends_on": df.depends_on or ""}
				group["sections"].append(section)
			continue
		if df.fieldtype == "Column Break":
			continue
		if df.hidden or df.fieldtype not in DISPLAY_TYPES_ALL or df.fieldname in unreadable:
			continue
		if section is None:
			section = {"label": "", "fields": [], "depends_on": ""}
			group["sections"].append(section)
		section["fields"].append(df)

	for g in groups:
		g["sections"] = [s for s in g["sections"] if s["fields"]]
	return [g for g in groups if g["sections"]]


from a3_sola.api.portal_fields import (  # noqa: E402  - grouped with the code that uses it
	DISPLAY_TYPES as DISPLAY_TYPES_ALL, INPUT_TYPES as INPUT_TYPES_ALL, detail_row, edit_spec,
	CHOICE_SOURCES, is_portal_file, link_choices, link_title,
	DEPENDENT_ALSO, DEPENDENT_LINKS, default_for, link_filters,
)


def _backlink_field(doctype, target):
	"""The Link field on `doctype` that points at `target`, or None."""
	for df in frappe.get_meta(doctype).get_link_fields():
		if df.options == target:
			return df.fieldname
	return None


def assigned_count(doc):
	"""How many people the record is assigned to now - its open assignments (ToDo)."""
	return len(set(frappe.get_all("ToDo", filters={"reference_type": doc.doctype, "reference_name": doc.name,
		"status": "Open"}, pluck="allocated_to")))


def attachment_count(doc):
	"""How many files are attached to the record."""
	return frappe.db.count("File", {"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "is_folder": 0})


def people_and_files_tiles(doc):
	"""The two counts every record page shows: who it is assigned to, and what is attached."""
	return [
		{"value": assigned_count(doc), "label": "Assigned", "icon": "user", "tone": "green"},
		{"value": attachment_count(doc), "label": "Attachments", "icon": "doc", "tone": "amber"},
	]


def record_snapshot(slug, doc):
	"""Tiles for the snapshot card: who it is assigned to, its attachments, linked records,
	plus age."""
	tiles = people_and_files_tiles(doc)
	for doctype, label, icon, tone in RECORD_LINKS.get(slug, []):
		if not frappe.db.exists("DocType", doctype):
			continue
		field = _backlink_field(doctype, doc.doctype)
		if not field:
			continue
		try:
			count = frappe.db.count(doctype, {field: doc.name})
		except frappe.PermissionError:
			count = 0
		tiles.append({"value": count, "label": label, "icon": icon, "tone": tone})
	tiles.append({
		"value": max(frappe.utils.cint(frappe.utils.date_diff(frappe.utils.today(), doc.creation)), 0),
		"label": "Days on file", "icon": "clipboard", "tone": "sky",
	})
	return tiles


def record_glance(doc):
	"""At-a-glance rows: the status, then the fields the doctype author put in its list view."""
	meta = doc.meta
	rows = []
	seen = set()
	ordered = [meta.get_field("status")] if meta.get_field("status") else []
	ordered += [f for f in meta.fields if f.in_list_view]
	unreadable = partner_hidden(meta)
	for df in ordered:
		if not df or df.fieldname in seen or df.fieldname == meta.title_field or df.hidden or df.fieldname in unreadable:
			continue
		if df.fieldtype not in DISPLAY_TYPES_ALL or df.fieldtype in ("Small Text", "Text", "Long Text", "Attach", "Attach Image"):
			continue
		seen.add(df.fieldname)
		row = detail_row(df, doc.get(df.fieldname))
		rows.append({"label": df.label, "kind": row["kind"], "text": row["value"], "slug": row.get("slug", "")})
		if len(rows) >= MAX_GLANCE:
			break
	return rows


def _record_about(doc):
	title = record_title(doc)
	return {
		"about": "{0}.".format(title),
		"created": frappe.utils.format_date(doc.creation, "medium"),
		"modified": frappe.utils.format_datetime(doc.modified, "medium"),
	}


def detail_context(context, slug, name):
	cfg = get_collection(slug)
	doc = load_record(slug, name)
	title = record_title(doc)
	fill_shell(
		context,
		active_route=f"/a3solaportal/{slug}",
		page_title=title,
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": cfg["title"], "href": f"/a3solaportal/{slug}"},
			{"label": title},
		],
	)
	groups = []
	for g in form_groups(doc.meta, cfg["title"]):
		sections = []
		for s in g["sections"]:
			rows = [detail_row(df, doc.get(df.fieldname)) for df in s["fields"]
			        if df.fieldname not in portal_hidden(doc.doctype) and not other_tasks_field(doc, df.fieldname)]
			if rows:
				sections.append({"label": s["label"] if s["label"] != g["label"] or len(g["sections"]) > 1 else "", "rows": rows})
		groups.append({"key": g["key"], "label": g["label"], "sections": sections})

	rows = [r for g in groups for s in g["sections"] for r in s["rows"]]
	filled = len([r for r in rows if r["kind"] != "empty"])

	context.collection = {**cfg, "slug": slug}
	context.record = doc
	context.title = title
	# A task's submitted document, its task completed: an admin or manager may reopen it.
	from a3_sola.api.tasks import reopen_offer

	context.reopen = reopen_offer(doc=doc)
	context.status = doc.get("status") if doc.meta.get_field("status") else None
	context.status_slug = (context.status or "").lower().replace(" ", "-")
	context.groups = groups
	context.filled, context.total = filled, len(rows)
	context.filled_pct = int(round(filled * 100 / len(rows))) if rows else 0
	context.tiles = record_snapshot(slug, doc)
	context.glance = record_glance(doc)
	context.update(_record_about(doc))
	context.can_write = is_editable(doc)
	context.edit_route = edit_route(slug, doc.name)
	if slug in PDF_SLUGS:
		context.pdf_route = "/api/method/a3_sola.api.portal_print.pdf?doctype={0}&name={1}".format(
			frappe.utils.quote(doc.doctype), frappe.utils.quote(doc.name))
	elif slug == "design-estimates":
		context.pdf_route = "/api/method/a3_sola.api.portal_estimate.download_pdf?name=" + frappe.utils.quote(doc.name)
	context.list_route = f"/a3solaportal/{slug}"
	context.submitted = frappe.utils.cint(doc.get("docstatus")) == 1
	from a3_sola.api.dealers import is_dealer_bill

	context.can_submit = (
		(slug in SUBMIT_SLUGS or (doc.doctype == "Sales Invoice" and doc.get("a3s_commission_status"))
			or (doc.doctype == "Purchase Invoice" and is_dealer_bill(doc)))
		and frappe.utils.cint(doc.get("docstatus")) == 0
		and bool(doc.meta.is_submittable)
		and bool(doc.has_permission("submit"))
	)
	context.back_link = {"href": context.list_route, "label": "Back to " + cfg["title"].lower()}
	context.submit_label = SUBMIT_LABELS.get(slug, "Submit")
	if doc.doctype == "Sales Invoice" and doc.get("a3s_commission_status"):
		# A dealer's sale: where its commission stands, and the Release button for Accounts.
		from a3_sola.api import dealers

		context.commission = dealers.release_context(doc)
		if context.commission and context.commission["pi"]:
			context.commission["pi_route"] = record_route("purchase-invoices", context.commission["pi"])
		context.head_actions_template = context.get("head_actions_template") or "templates/includes/portal_commission.html"
	if doc.doctype == "Purchase Invoice":
		# A dealer's commission invoice: Accounts pays it from here.
		from a3_sola.api import dealers

		context.commission = dealers.commission_invoice_context(doc)
		if context.commission:
			context.head_actions_template = context.get("head_actions_template") or "templates/includes/portal_commission.html"
	if doc.doctype == "Site Survey":
		# The survey as the team's paper Site Survey Report, to view or download.
		from a3_sola.api import survey_print

		context.print_buttons = [
			{"label": "View Site Survey Report", "url": survey_print.url(doc.name), "icon": "eye"},
			{"label": "Download Site Survey Report", "url": survey_print.url(doc.name, download=True), "icon": "download"},
		]
		context.head_actions_template = context.get("head_actions_template") or "templates/includes/portal_print_buttons.html"
	if doc.doctype == "Subsidy Eligibility Check" and not context.get("head_actions_template"):
		# The customer's documents and where they differ, as a PDF to view and send to them.
		from a3_sola.api import eligibility_print, portal_share

		context.share = portal_share.share_links(doc, eligibility_print.url(doc.name))
		context.head_actions_template = "templates/includes/portal_share.html"
	# A task's document is reached from its project's board, and leads back there.
	if slug in TASK_SLUGS and doc.get("solar_installation"):
		context.back_link = {"href": record_route("projects", doc.solar_installation), "label": "Back to project"}
		context.claim = task_claim(doc.solar_installation, tasks_code_for(doc))
		context.task_people = task_people(doc.solar_installation, tasks_code_for(doc))
		context.task_papers = task_papers(doc.solar_installation, tasks_code_for(doc), doc.name)
		context.task_missing = task_missing(doc.solar_installation, tasks_code_for(doc))
		from a3_sola.api import portal_share

		if doc.doctype == "Installation Work Order":
			# The job for the contractor, and its PDF to view, download and send to them.
			from a3_sola.api import work_order_print

			context.job_card = job_card(doc.solar_installation, None, doc)
			if not context.get("head_actions_template"):
				context.share = portal_share.share_links(doc, work_order_print.url(doc.name))
				context.head_actions_template = "templates/includes/portal_share.html"
		if portal_share._is_purchase_list(doc) and not context.get("head_actions_template"):
			# The purchase list to view, download, and send to the supplier by WhatsApp or email.
			from a3_sola.api import purchase_list

			context.share = portal_share.share_links(doc, purchase_list.url(doc.name))
			context.pending_card = pending_card(doc, can_tick=True)
			# What the supplier could not give, once marked: its own list for the next supplier.
			pending = purchase_list.pending_rows(doc)
			if pending:
				context.share_pending = portal_share.share_links(doc, purchase_list.url(doc.name, pending=True),
					part=portal_share.PENDING)
				context.share_pending["count"] = len(pending)
			context.head_actions_template = "templates/includes/portal_purchase_share.html"
		# The task's papers are on its Attachments card (portal_attachments.html), not in the head.

		# A task's people are its own (the strip in the head); the to-do card would be a second list.
		context.hide_assignment = bool(context.task_people)
	context.chain_steps = portal_chain.steps_for(doc)
	# A chain step that ERPNext maps for us is posted from this page, so it needs the
	# record's identity and a CSRF token.
	context.record_doctype = doc.doctype
	context.record_name = doc.name
	context.assignees = assignments.assignees(doc.doctype, doc.name)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.item_table = item_table(slug, doc)
	if context.item_table:
		context.extra_template = "templates/includes/portal_item_table.html"
	elif doc.doctype == "Solar Billing Plan":
		# Each milestone's Sales Invoice, or a button that makes it once the milestone is due or paid.
		from a3_sola.api import billing

		context.milestone_invoices = [{
			"name": r.milestone_name, "amount": r.milestone_amount, "received": r.get("received_amount"),
			"invoice": r.sales_invoice, "invoice_status": r.invoice_status,
			"invoice_route": record_route("sales-invoices", r.sales_invoice) if r.sales_invoice else None,
			"can_invoice": not r.sales_invoice and billing.invoiceable(r) and doc.docstatus == 1 and doc.has_permission("write"),
		} for r in doc.milestones]
		context.extra_template = "templates/includes/portal_billing_invoices.html"
	elif doc.doctype == "Subsidy Eligibility Check":
		# The rules the check ran and what each found, warnings first in the reader's eye.
		context.extra_template = "templates/includes/portal_eligibility_rules.html"
	context.form_validity = form_validity_banners(doc)
	return context


#: Show-when rules the portal's edit form adds to a doctype's own, as {doctype: {field: rule}}.
PORTAL_SHOW_WHEN = {}

#: Values the edit form offers for blank fields, as {doctype: fn(doc) -> (where from, {field: value})}.
#: Only offered: the box is filled in the browser when the field shows, and nothing is
#: written until it is saved. A project's loan is usually with the consumer's own bank;
#: when it is not, the person overtypes it, and the consumer's record keeps its own details.
def _section_engineer(doc):
	"""Form 2 and Form 3: the Assistant Engineer and phone the job's section has on record."""
	if doc.get("pack_type") not in ("KSEB Form 2", "KSEB Form 3"):
		return "DISCOM Section", {}
	values = {}
	if doc.get("pack_type") == "KSEB Form 2" and doc.get("solar_installation"):
		inst = frappe.get_cached_doc("Solar Installation", doc.solar_installation)
		values.update({
			"net_meter_mode": inst.get("net_meter_mode") or "Not Installed",
		})
	section = frappe.db.get_value("Solar Installation", doc.get("solar_installation"), "discom_section") \
		if doc.get("solar_installation") else None
	if not section:
		return "Project", values
	ae = frappe.db.get_value("DISCOM Section", section,
		["assistant_engineer_name", "assistant_engineer_phone"], as_dict=True) or frappe._dict()
	values.update({"ae_name": ae.assistant_engineer_name, "ae_phone": ae.assistant_engineer_phone})
	return "Project / DISCOM Section", values


PORTAL_PREFILL = {
	"Document Pack": _section_engineer,
	"Solar Installation": lambda doc: (
		"Solar Consumer", installation_lead.consumer_bank(doc.solar_consumer, doc.lender)
	),
	"Solar Consumer": lambda doc: ("customer name", {"bank_account_holder_name": doc.consumer_name}),
	# The Jan Samarth task's Digital Approval Letter: the branch's address, the loan's terms, the
	# day it was applied for and its status (api/approval_letter.loan_values).
	"Loan Application": lambda doc: ("approval letter", _loan_letter(doc)),
}

#: A value that still means "not filled in" on an edit form, so an offered value replaces it:
#: a loan still Not Applied once its approval letter is in.
PORTAL_PREFILL_OVER = {
	# "*": whatever it holds, where the offered value differs - the letter's Jan Samarth ID is the
	# official one.
	"Loan Application": {"status": "Not Applied", "jan_samarth_id": "*"},
}


def _loan_letter(doc):
	from a3_sola.api import approval_letter

	return approval_letter.loan_values(approval_letter.job_letter(doc.get("solar_installation")))

#: Fields that follow another while they still match it, as {doctype: {field: source}}: the
#: account holder is the consumer until somebody says otherwise, so renaming the consumer
#: renames an untouched holder too.
PORTAL_FOLLOWS = {
	"Solar Consumer": {"bank_account_holder_name": "consumer_name"},
}

#: Totals the form adds up as their parts are typed, as {doctype: {field: (parts)}}. Still
#: editable: one typed over stops following, as the server keeps it (Site Survey).
from a3_sola.solar_crm.doctype.site_survey.site_survey import CABLE_TOTALS  # noqa: E402

PORTAL_SUMS = {
	"Site Survey": CABLE_TOTALS,
}


#: Fields that belong to one task only, so the other tasks' forms leave them out: the structure
#: details are Structure Material Procurement's, the material BOM is Material Procurement's.
TASK_ONLY_FIELDS = {("Installation Task", f): "SPROC" for f in (
	"structure_bom", "structure_roof_type", "structure_capacity_kw", "structure_procured_on",
	"structure_notes", "structure_drawing_attachment")}
TASK_ONLY_FIELDS[("Installation Task", "material_bom")] = "PROC"


def other_tasks_field(doc, fieldname):
	"""True for a field that belongs to a different task than `doc` (TASK_ONLY_FIELDS)."""
	return TASK_ONLY_FIELDS.get((doc.doctype, fieldname), doc.get("task_code")) != doc.get("task_code")


def edit_fields_for(doc, first_label=None):
	"""The fields the edit form renders, grouped like the form, with current values.

	Reused verbatim by the update endpoint as its allow-list, so the two never drift: a
	field the form does not render is a field the endpoint refuses to set.
	"""
	# A submitted record offers only what it may still change.
	only = EDITABLE_AFTER_SUBMIT.get(doc.doctype) if frappe.utils.cint(doc.get("docstatus")) == 1 else None
	if frappe.utils.cint(doc.get("docstatus")) == 1 and only is None:
		return []
	groups = []
	for g in form_groups(doc.meta, first_label):
		sections = []
		for s in g["sections"]:
			specs = []
			for df in s["fields"]:
				if ((df.fieldtype not in INPUT_TYPES_ALL and not is_portal_file(doc.doctype, df))
						or df.read_only or df.fieldname in AUTO_FIELDS
						or df.fieldname in portal_hidden(doc.doctype)
						# A task's document: its people are the task's, in the Assigned to strip.
						or (df.fieldname == "assigned_to" and doc.doctype in TASK_DOCTYPES_WITH_PEOPLE)
						or (only is not None and df.fieldname not in only)
						or other_tasks_field(doc, df.fieldname)):
					continue
				spec = edit_spec(df, doc.get(df.fieldname), doc)
				if doc.doctype == "Solar Installation" and df.fieldname == "net_meter_mode" and not doc.net_meter_mode:
					spec["value"] = "Not Installed"
				# Shown only with the answer it belongs to, as the desk's depends_on does - the
				# field's own rule, else its section's.
				spec["show_when"] = (
					PORTAL_SHOW_WHEN.get(doc.doctype, {}).get(df.fieldname) or show_when_expr(df)
					or section_show_when(s.get("depends_on"))
				)
				specs.append(spec)
			if specs:
				sections.append({"label": s["label"] if s["label"] != g["label"] or len(g["sections"]) > 1 else "", "fields": specs})
		if sections:
			groups.append({"key": g["key"], "label": g["label"], "sections": sections})
	return groups


def apply_prefill(doc, groups):
	"""Mark each blank field in `groups` with the value it is offered (PORTAL_PREFILL), and
	each field that follows another (PORTAL_FOLLOWS) or adds others up (PORTAL_SUMS).

	A value the record already has is never replaced. Kept off `edit_fields_for`, which is
	also the save allow-list and has no use for the lookup.
	"""
	rule = PORTAL_PREFILL.get(doc.doctype)
	follows = PORTAL_FOLLOWS.get(doc.doctype, {})
	sums = PORTAL_SUMS.get(doc.doctype, {})
	over = PORTAL_PREFILL_OVER.get(doc.doctype, {})
	if not (rule or follows or sums):
		return groups
	source, values = rule(doc) if rule else ("", {})
	for g in groups:
		for s in g["sections"]:
			for spec in s["fields"]:
				value = values.get(spec["fieldname"])
				replaces = over.get(spec["fieldname"])
				blank = spec["value"] in ("", None, 0, "0", 0.0) or spec["value"] == replaces or (
					replaces == "*" and spec["value"] != value)
				if value not in (None, "", 0) and blank:
					spec["prefill"] = value
					spec["prefill_from"] = source
					spec["prefill_over"] = over.get(spec["fieldname"])
				if spec["fieldname"] in follows:
					spec["follows"] = follows[spec["fieldname"]]
				if spec["fieldname"] in sums:
					spec["sum_of"] = ",".join(sums[spec["fieldname"]])
	return groups


def edit_allowlist(doc):
	return {spec["fieldname"]: spec for g in edit_fields_for(doc) for s in g["sections"] for spec in s["fields"]}


def edit_context(context, slug, name):
	cfg = get_collection(slug)
	doc = load_record(slug, name, "write")
	title = record_title(doc)
	fill_shell(
		context,
		active_route=f"/a3solaportal/{slug}",
		page_title="Edit " + title,
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": cfg["title"], "href": f"/a3solaportal/{slug}"},
			{"label": title, "href": record_route(slug, doc.name)},
			{"label": "Edit"},
		],
	)
	context.collection = {**cfg, "slug": slug}
	context.record = doc
	context.title = title
	context.groups = apply_prefill(doc, edit_fields_for(doc, cfg["title"]))
	if doc.doctype == "Installation Task":
		from a3_sola.api.structure_bom import MATERIAL_LISTS

		context.bom_follow = (MATERIAL_LISTS.get(doc.get("task_code")) or (None, None))[1]
	context.view_route = record_route(slug, doc.name)
	context.back_link = {"href": context.view_route, "label": "Back to " + cfg["singular"]}
	context.endpoint = "a3_sola.api.portal_crud.update_record"
	context.item_table = item_table(slug, doc, editable=True)
	if doc.doctype == "Installation Work Order":
		context.job_card = job_card(doc.solar_installation, None, doc)
	if doc.doctype == "Installation Task" and doc.get("task_code") in ("SPROC", "PROC"):
		context.pending_card = pending_card(doc, can_tick=False)
	context.update(_record_about(doc))
	# A project task's document, not yet done: completed from here (tasks.complete_from_page).
	if slug in TASK_SLUGS and doc.get("solar_installation") and tasks_code_for(doc):
		row = frappe.db.get_value("Installation Stage Log", {"parent": doc.solar_installation,
			"parenttype": "Solar Installation", "stage_code": tasks_code_for(doc)}, "status")
		context.complete_task = row not in ("Completed", "Skipped")
	context.form_validity = form_validity_banners(doc)
	# The POST is an unsafe method on an authenticated session, so it needs a CSRF token.
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def form_validity_banners(doc):
	"""How long the job's Form 1 or Form 2 has left (api/form_validity): every running form
	on the job's own page, the task's own form on a Form 1, Form 2 or Form 3 task's page."""
	from a3_sola.api import form_validity

	if doc.doctype == "Solar Installation":
		return form_validity.banners(doc.name)
	code = tasks_code_for(doc) if doc.get("solar_installation") else None
	return form_validity.banners(doc.solar_installation, code) if code else []


def pending_card(doc, can_tick=True):
	"""A procurement task's Pending Items card (portal_pending_items.html): the items awaited
	first, then the received ones as the record. Ticked on the task's page while it is open."""
	from frappe.utils import flt, format_date

	rows = sorted(doc.get("pending_items") or [], key=lambda r: (bool(r.received), r.idx))
	open_ = len([r for r in rows if not r.received])
	tick = can_tick and doc.docstatus == 0 and bool(doc.has_permission("write"))
	return {
		"task": doc.name, "open": open_, "can_tick": tick,
		"note": "" if can_tick else "Tick items Received on the task's page, after saving the list.",
		"rows": [{"row": r.name, "material": r.material, "qty": "{0:g}".format(flt(r.qty)), "uom": r.uom,
			"marked_on": format_date(r.marked_on, "d MMM yyyy") if r.marked_on else "", "supplier": r.supplier,
			"received": bool(r.received), "received_on": format_date(r.received_on, "d MMM") if r.received_on else ""}
			for r in rows],
	}


# ================================================================ line-item tables
# A collection with `item_table` edits that child table on its own create and edit pages,
# as rows in a grid, and shows it on its detail page. The columns are the child doctype's
# own fields; the read-only ones (the row amount) are worked out, never posted.

#: Child field types the rows grid can take as input.
ITEM_INPUT_TYPES = {"Data", "Select", "Int", "Float", "Currency", "Percent"}
ITEM_NUMERIC = {"Int", "Float", "Currency", "Percent"}


def item_table(slug, doc=None, editable=False):
	"""The rows grid for this collection, with `doc`'s rows when there is one, or None.

	`editable` renders it as inputs inside the page's form; otherwise it is a read-only table.
	A collection whose grid depends on the record (`item_table_by`: field, {value: table})
	shows the record's table, and none for a record without one.
	"""
	cfg = get_collection(slug)
	fieldname = cfg.get("item_table")
	by = cfg.get("item_table_by")
	if by:
		fieldname = by[1].get(doc.get(by[0])) if doc is not None else None
	if not fieldname:
		return None
	parent = frappe.get_meta(cfg["doctype"])
	table_df = parent.get_field(fieldname)
	child = frappe.get_meta(table_df.options)
	columns = []
	# A collection may name its columns (a delivery note's few of its many); those may be links,
	# picked from a list as the form's own link fields are.
	named = cfg.get("item_columns")
	for df in [child.get_field(f) for f in named] if named else child.fields:
		if not named and (df.hidden or df.fieldtype not in ITEM_INPUT_TYPES):
			continue
		columns.append({
			"choices": link_choices(df.options) if editable and df.fieldtype == "Link" else None,
			"fieldname": df.fieldname, "label": _(df.label), "type": df.fieldtype,
			"reqd": bool(df.reqd), "readonly": bool(df.read_only), "default": df.default or "",
			"options": (df.options or "").split("\n") if df.fieldtype == "Select" else None,
			"numeric": df.fieldtype in ITEM_NUMERIC,
		})
	rows, display = [], []
	for row in (doc.get(fieldname) if doc else None) or []:
		rows.append({c["fieldname"]: row.get(c["fieldname"]) for c in columns})
		display.append([
			frappe.format_value(row.get(c["fieldname"]), child.get_field(c["fieldname"]), row) if c["numeric"]
			else (row.get(c["fieldname"]) or "")
			for c in columns
		])
	total = doc.get("total_amount") if doc else 0
	spec = {
		"fieldname": fieldname, "label": _(table_df.label), "reqd": bool(table_df.reqd), "editable": editable,
		"columns": columns, "rows": rows, "display": display, "rule": cfg.get("row_amount") or "",
		"total_label": _(parent.get_label("total_amount")),
		"total": frappe.format_value(total, parent.get_field("total_amount"), doc) if doc and parent.has_field("total_amount") else "",
		"show_total": cfg.get("item_total", True),
	}
	# What the grid's script starts from, embedded in a <script> tag: "</" is escaped so a
	# row's text can never close that tag.
	spec["json"] = frappe.as_json({k: spec[k] for k in ("columns", "rows", "rule")}).replace("</", "<\\/")
	return spec


def create_from_hint(slug):
	"""Where a record whose rows the blank form cannot add is made instead: the records whose
	page carries a button that brings the rows across (portal_chain steps with a mapper)."""
	sources = [next((c["singular"] for c in COLLECTIONS.values() if c["doctype"] == doctype), doctype.lower())
		for doctype, steps in portal_chain.CHAIN.items() for step in steps if step["slug"] == slug and step.get("via")]
	if not sources:
		return _("Create it from the record it comes from, which brings its rows across.")
	cfg = get_collection(slug)
	return _("Open the {0} it is for and use Create {1} there: it brings the rows across.").format(
		" or ".join(sources), cfg["singular"])


def item_rows(slug, posted, doc=None):
	"""The posted rows, kept to the grid's editable columns: the browser sets nothing else.

	`posted` is the JSON the grid carries in its hidden `__items` input. Blank rows are
	dropped so an untouched last line does not fail validation.
	"""
	spec = item_table(slug, doc)
	if not spec:
		return None
	editable = [c for c in spec["columns"] if not c["readonly"]]
	rows = frappe.parse_json(posted) if isinstance(posted, str) else posted
	out = []
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		clean = {}
		for c in editable:
			value = row.get(c["fieldname"])
			if c["numeric"]:
				clean[c["fieldname"]] = frappe.utils.flt(value) if value not in (None, "") else None
			else:
				clean[c["fieldname"]] = (str(value).strip() or None) if value is not None else None
		# A field still at its default (a unit of "Nos", a type of "Amount") is not an entry.
		if any(not _at_default(c, v) for c, v in zip(editable, clean.values())):
			out.append(clean)
	return spec["fieldname"], out


def _at_default(column, value):
	if value in (None, ""):
		return True
	if column["numeric"]:
		return frappe.utils.flt(value) == frappe.utils.flt(column["default"])
	return str(value) == column["default"]


# ================================================================ lead-first create form
# The project create page mirrors the desk's Solar Installation form: the Lead is asked for
# first and alone, and once it is chosen every tab of the form appears already filled in
# from the records the lead has built up. Fields the desk fetches or computes are shown
# read-only; tables the desk copies from the estimate are shown as they will be copied.

LEAD_FIRST_FIELD = "lead"
#: Estimate tables the project page lets a person add rows to, in a popup, as the estimate does.
EDITABLE_TABLES = ("panels", "inverters", "kseb_expenses", "mounting_expenses", "installation_expenses")
#: Sections the page narrows: only these fields are asked for, and the section leads its tab
#: as a box of its own. The rest of the section is filled on save from the package, the
#: estimate and the panel rows, so it is not put in front of the person.
NARROWED_SECTIONS = {"System Summary": ("solar_package", "capacity_kw")}
#: Sections left off the create page: all worked out once the job is saved and running.
SKIPPED_SECTIONS = ("Progress",)
#: Tabs whose every section is a box of its own.
SPLIT_TABS = ("details", "system", "execution", "commercials")
#: The job's task table: built from the stage template, and added to in a popup.
TASK_TABLE = "stages"
#: Task columns the table shows. The document a task runs in exists only once the job does.
TASK_COLUMNS = ("stage_code", "stage_name", "activity_scope", "status", "planned_start_date", "planned_date",
	"assigned_to", "due_date")


def _child_columns(child_doctype, every_field=False):
	"""Columns for a child table: its list-view fields (else its first few), or all of them."""
	meta = frappe.get_meta(child_doctype)
	usable = [df for df in meta.fields if not df.hidden and df.fieldtype in DISPLAY_TYPES_ALL]
	listed = usable if every_field else ([df for df in usable if df.in_list_view] or usable[:5])
	return [{"fieldname": df.fieldname, "label": df.label, "type": df.fieldtype} for df in listed]


def lead_first_groups(meta):
	"""Every tab and section of the desk form, as specs the create page can render.

	Editable fields become inputs, read-only ones become read-only inputs that only show
	once they hold a value (as the desk hides an empty read-only field), and read-only
	tables become display tables. The lead field itself is returned separately, carrying
	the fields that share its section (the lead's name and mobile) as `companions`, so they
	sit beside it in the first box.
	"""
	lead_spec, groups, group, section, lead_section = None, [], None, None, None

	def open_group(label, key):
		g = {"key": key, "label": label, "sections": []}
		groups.append(g)
		return g

	def open_section(label):
		s = {"label": label or "", "fields": [], "tables": [], "show_when": ""}
		group["sections"].append(s)
		return s

	for df in meta.fields:
		if df.fieldtype == "Tab Break":
			if (df.label or "").strip().lower() in SKIP_TABS:
				group = section = None
				continue
			group, section = open_group(df.label or "Details", frappe.scrub(df.label or df.fieldname)), None
			continue
		if group is None and not groups:
			group = open_group("Details", "details")
		if group is None:
			continue
		if df.fieldtype == "Section Break":
			if df.label or section is None:
				section = open_section(df.label)
				section["show_when"] = show_when_expr(df)
			continue
		if df.fieldtype == "Column Break" or df.hidden or df.fieldname in AUTO_FIELDS:
			continue
		if df.fieldname == "amended_from":
			continue
		if df.fieldname == LEAD_FIRST_FIELD:
			lead_spec = edit_spec(df, None)
			lead_spec["companions"] = []
			lead_section = section
			continue
		if section is None:
			section = open_section("")

		# Read-only tables are copied from the estimate on save, so they are shown as they
		# will arrive. Tables the job builds for itself (tasks, documents, serials) are not.
		if df.fieldtype in ("Table", "Table MultiSelect"):
			if df.fieldname == TASK_TABLE:
				child = frappe.get_meta(df.options)
				section["tables"].append({
					"fieldname": df.fieldname, "label": df.label, "editable": True,
					"columns": [{"fieldname": f, "label": child.get_field(f).label, "type": child.get_field(f).fieldtype}
						for f in TASK_COLUMNS],
				})
			elif df.read_only:
				editable = df.fieldname in EDITABLE_TABLES
				section["tables"].append({
					"fieldname": df.fieldname, "label": df.label, "editable": editable,
					"columns": _child_columns(df.options, every_field=editable),
				})
			continue
		if df.fieldtype not in INPUT_TYPES_ALL or df.fieldtype == "Attach Image":
			continue
		spec = edit_spec(df, None)
		spec["readonly"] = bool(df.read_only)
		spec["show_when"] = show_when_expr(df)
		if spec["readonly"] and df.fieldtype == "Link":
			spec["choices"], spec["many"] = [], True  # displayed, never chosen
		narrowed = NARROWED_SECTIONS.get(section["label"])
		if narrowed and df.fieldname not in narrowed:
			continue
		if lead_section is not None and section is lead_section:
			lead_spec["companions"].append(spec)
		else:
			section["fields"].append(spec)

	for g in groups:
		g["sections"] = [
			s for s in g["sections"] if (s["fields"] or s["tables"]) and s["label"] not in SKIPPED_SECTIONS
		]
	# A tab with nothing to type (Documents, Warranty & Serials) holds only what the job
	# works out once saved, so a new project has nothing to put there.
	groups = [g for g in groups if any(not f["readonly"] for s in g["sections"] for f in s["fields"])]
	for g in groups:
		g["boxes"] = _boxes(g, every_section=g["key"] in SPLIT_TABS)
	return lead_spec, groups


def _boxes(group, every_section=False):
	"""How a tab's sections are laid out as boxes (cards), each with an optional heading.

	A narrowed section (`NARROWED_SECTIONS`) leads its tab in a box of its own. A tab in
	`SPLIT_TABS` gives every section a box of its own. Elsewhere a table - the panels,
	the inverters, each list of expenses - gets its own box headed by its section, and the
	sections between them share one box. That shared box keeps the tab's name as its
	heading only when nothing on the tab was boxed apart, since the tab bar already says it.
	"""
	boxes, shared = [], None
	leading = [s for s in group["sections"] if s["label"] in NARROWED_SECTIONS]
	for s in leading:
		boxes.append({"title": s["label"], "sections": [s]})
	for s in group["sections"]:
		if s in leading:
			continue
		if every_section or (s["tables"] and not s["fields"]):
			boxes.append({"title": s["label"] or group["label"], "sections": [s]})
			shared = None
		else:
			if shared is None:
				shared = {"title": "", "sections": []}
				boxes.append(shared)
			shared["sections"].append(s)
	if len(boxes) == 1 and not boxes[0]["title"]:
		boxes[0]["title"] = group["label"]
	return boxes


def lead_first_allowlist(meta):
	"""The fields the lead-first create endpoint may set: the editable ones on the page."""
	lead_spec, groups = lead_first_groups(meta)
	allowed = {lead_spec["fieldname"]: lead_spec} if lead_spec else {}
	for spec in (lead_spec or {}).get("companions", []):
		if not spec["readonly"]:
			allowed[spec["fieldname"]] = spec
	for g in groups:
		for s in g["sections"]:
			for spec in s["fields"]:
				if not spec["readonly"]:
					allowed[spec["fieldname"]] = spec
	return allowed


def section_show_when(depends_on):
	"""A section's `depends_on` as a show-when rule for each of its fields, or "".

	The shapes a field's own rule takes (show_when_expr), and `eval:["a","b"].includes(doc.field)`,
	written "field=a|b" - an Installation Task's sections, one per task code.
	"""
	expr = (depends_on or "").strip()
	rule = show_when_expr(frappe._dict(depends_on=expr))
	if rule:
		return rule
	match = re.match(r"^eval:\[(.*)\]\.includes\(doc\.([a-z0-9_]+)\)$", expr)
	if not match:
		return ""
	values = re.findall(r"[\"']([^\"']*)[\"']", match.group(1))
	return "{0}={1}".format(match.group(2), "|".join(values)) if values else ""


def show_when_expr(df):
	"""`show_when` plus the bare truthy form `eval:doc.field`, which the desk uses for checks."""
	rule = show_when(df)
	if rule:
		return rule
	match = re.match(r"^eval:doc\.([a-z0-9_]+)$", (df.get("depends_on") or "").strip())
	return match.group(1) if match else ""


def lead_first_context(context, slug):
	cfg = get_collection(slug)
	meta = frappe.get_meta(cfg["doctype"])
	fill_shell(
		context,
		active_route=f"/a3solaportal/{slug}",
		page_title="New " + cfg["singular"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": cfg["title"], "href": f"/a3solaportal/{slug}"},
			{"label": "New"},
		],
	)
	context.collection = {**cfg, "slug": slug}
	context.lead_field, context.groups = lead_first_groups(meta)
	# Arrived from a lead's page: start with it chosen.
	preset = (frappe.form_dict.get("lead") or "").strip()
	if not preset and frappe.form_dict.get("source_dt") == "Lead":
		preset = (frappe.form_dict.get("source") or "").strip()
	if preset and context.lead_field and frappe.db.exists("Lead", preset):
		context.lead_field = {
			**edit_spec(meta.get_field(LEAD_FIRST_FIELD), preset),
			"companions": context.lead_field["companions"],
		}
	# Versioned by the script's own change time: the site's asset version only moves on a
	# build, so an edited script would otherwise be served from the browser's cache.
	context.script_version = int(os.path.getmtime(frappe.get_app_path("a3_sola", "public", "js", "portal_lead_first_form.js")))
	context.row_editor_json = frappe.as_json(row_editor(meta))
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def row_editor(meta):
	"""What the add-row popup needs for each editable table, and the dropdowns it offers.

	The fields, their choices and which make list follows which variant are the design
	estimate builder's own (`portal_estimate.SECTIONS`), so a row added on the project is
	asked for exactly as it is on the estimate. `computed` are worked out on save.
	"""
	from a3_sola.api.portal_estimate import INPUT, SECTION_BY_KEY, _choices

	company = frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")
	tables = {}
	for key in EDITABLE_TABLES:
		spec = SECTION_BY_KEY[key]
		child = frappe.get_meta(meta.get_field(key).options)
		fields = []
		for f in spec["fields"]:
			df = child.get_field(f["fieldname"])
			fields.append({
				"fieldname": df.fieldname, "label": _(df.label), "reqd": bool(df.reqd),
				"input": "select" if f.get("choices") else INPUT.get(df.fieldtype, "text"),
				"choices": f.get("choices"), "filter_by": f.get("filter_by"), "default": df.default or "",
			})
		tables[key] = {"label": _(spec["label"]), "fields": fields}
	choices = _choices(frappe._dict(company=company))
	tables[TASK_TABLE] = _task_editor(meta, choices)
	return {"tables": tables, "choices": choices}


def _task_editor(meta, choices):
	"""The task popup: every field a person sets on a task. On a task the template gave the
	job, the template's own fields are shown locked; a task added by hand sets them all."""
	from a3_sola.api.stages import TASK_JOB_FIELDS, TASK_OWN_FIELDS

	child = frappe.get_meta(meta.get_field(TASK_TABLE).options)
	inputs = {"Date": "date", "Int": "number", "Float": "number", "Currency": "number",
		"Check": "check", "Small Text": "textarea", "Text": "textarea"}
	fields = []
	for fieldname in TASK_OWN_FIELDS + TASK_JOB_FIELDS:
		df = child.get_field(fieldname)
		spec = {
			"fieldname": fieldname, "label": _(df.label), "default": df.default or "",
			"reqd": fieldname in ("stage_code", "stage_name"), "locked_on_template": fieldname in TASK_OWN_FIELDS,
			"input": inputs.get(df.fieldtype, "text"),
		}
		if df.fieldtype in ("Select", "Link"):
			key = "task_" + fieldname
			choices[key] = (
				[{"value": o, "label": o} for o in (df.options or "").split("\n") if o]
				if df.fieldtype == "Select" else link_choices(df.options)
			)
			spec.update({"input": "select", "choices": key})
		fields.append(spec)
	return {"label": _("Task"), "fields": fields}
