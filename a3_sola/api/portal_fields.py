# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""How the portal shows and edits one field, for any doctype.

A detail page turns a value into a display row; an edit page turns a field into a form
spec. Both decisions come from the field's own metadata, so a page built from these
helpers shows a relabelled custom field under its new label without a change here. The
Lead pages and the metadata-driven collection pages share this module so the two never
render the same field two different ways.
"""

import frappe
from frappe.utils import cint, flt, fmt_money, format_date, format_datetime

# Field types a plain form can capture. Anything else is shown on the detail page only.
INPUT_TYPES = {
	"Data", "Select", "Link", "Date", "Datetime", "Int", "Float", "Currency", "Percent",
	"Check", "Small Text", "Text", "Phone",
}
# Field types a detail page can show as text or a link.
DISPLAY_TYPES = INPUT_TYPES | {"Attach", "Attach Image", "Read Only", "Long Text"}

#: A picture is the one attachment every portal form can capture: it uploads on choice
#: and the form then carries the resulting file URL like any other value.
INPUT_TYPES = INPUT_TYPES | {"Attach Image"}

#: Attach fields a portal form captures as a file (a PDF or a picture) the same way, by
#: doctype. Named one by one: any other attachment stays on the detail page and the desk.
PORTAL_FILE_FIELDS = {
	"Installation Task": {"feasibility_report", "approval_letter"},
	"Solar Consumer": {"cancelled_cheque"},
}


def is_portal_file(doctype, df):
	return df.fieldtype == "Attach" and df.fieldname in PORTAL_FILE_FIELDS.get(doctype, ())
NUMERIC_TYPES = {"Int", "Float", "Currency", "Percent"}
LINK_CHOICE_LIMIT = 300
#: KSEB's directory has some 820 section offices; all of them are offered.
SECTION_CHOICE_LIMIT = 2000
TRUE = {"1", "true", "on", "yes"}


def format_value(value, df):
	"""A value as a person would read it. Plain text, never HTML."""
	if value in (None, ""):
		return ""
	fieldtype = df.fieldtype
	if fieldtype == "Check":
		return "Yes" if cint(value) else "No"
	if fieldtype == "Date":
		return format_date(value, "medium")
	if fieldtype == "Datetime":
		return format_datetime(value, "medium")
	if fieldtype == "Currency":
		return fmt_money(value)
	if fieldtype == "Percent":
		return "{0}%".format(flt(value, 1))
	if fieldtype == "Float":
		precision = cint(df.precision) if df.precision else 2
		return "{0:,.{p}f}".format(flt(value), p=precision)
	if fieldtype == "Int":
		return "{0:,}".format(cint(value))
	return str(value)


def detail_row(df, value):
	"""One label/value row for a detail page, with the kind of thing the value is."""
	row = {"fieldname": df.fieldname, "label": df.label, "kind": "text", "value": "", "href": None, "external": False}
	# A numeric field that was never filled in reads as 0; "not set" is what a person means.
	if value in (None, "") or (df.fieldtype in ("Float", "Currency", "Percent") and not flt(value)):
		row["kind"] = "empty"
		return row

	row["value"] = format_value(value, df)
	if df.fieldname == "status":
		row["kind"] = "badge"
		row["slug"] = str(value).lower().replace(" ", "-")
	elif df.options == "Email" and df.fieldtype == "Data":
		row["kind"] = "link"
		row["href"] = "mailto:" + str(value)
	elif df.options == "Phone" or df.fieldtype == "Phone":
		row["kind"] = "link"
		row["href"] = "tel:" + str(value).replace(" ", "")
	elif df.fieldname == "website" or (df.fieldtype == "Data" and df.options == "URL"):
		url = str(value)
		row["kind"] = "link"
		row["href"] = url if url.startswith(("http://", "https://")) else "https://" + url
		row["external"] = True
		row["copy"] = True
	elif df.fieldtype in ("Attach", "Attach Image"):
		row["kind"] = "link"
		row["href"] = str(value)
		row["value"] = "View file"
		row["external"] = True
	elif df.fieldtype in ("Small Text", "Text", "Long Text"):
		row["kind"] = "multiline"
	elif df.fieldtype in ("Select", "Check"):
		row["kind"] = "pill"
	elif df.fieldtype == "Link":
		row["value"] = link_title(df.options, value)
	return row


def link_title(doctype, name):
	"""The linked record's title where its doctype has one, else its id.

	Series-named records (SOL-DISCOM-00001) mean nothing to a person; the DISCOM's name
	does. Cached per request because a page shows the same link more than once.
	"""
	if not name or not doctype:
		return name or ""
	cache = getattr(frappe.local, "_a3s_link_titles", None)
	if cache is None:
		cache = frappe.local._a3s_link_titles = {}
	key = (doctype, name)
	if key not in cache:
		title = name
		try:
			title_field = frappe.get_meta(doctype).title_field
			if title_field and title_field != "name":
				title = frappe.db.get_value(doctype, name, title_field) or name
		except Exception:
			title = name
		cache[key] = str(title)
	return cache[key]


#: Records that are never a reference list, whatever their shape: people, parties and the
#: system's own setup.
NOT_REFERENCE = {
	"User", "Role", "Role Profile", "DocType", "Module Def", "Company", "Customer", "Supplier", "Contact",
	"Address", "Employee", "Lead", "Opportunity", "Solar Consumer", "Sales Partner", "Bank Account",
	"Payment Terms Template", "Letter Head", "Print Format", "Coupon Code", "Auto Repeat",
}
#: Reference lists a company keeps for itself - its roof types, makes and the packages it
#: sells. Offered like the shared ones, but only its own company's (api/permissions), never
#: another tenant's. DISCOMs and their sections, tariffs and subsidy schemes are not here:
#: every company shares them, and with no company field they are open references already.
COMPANY_REFERENCE = {
	"KSEB Tariff Category", "Roof Type",
	"Component Make", "Solar Package", "Balance of System Package",
}


def is_open_reference(doctype, user=None):
	"""Whether a staff member may be offered the records of `doctype` in a dropdown without a
	role that reads it: a plain reference list - places, the board's sections and tariffs,
	sources, segments - shared across the site.

	A partner (a dealer, a contractor) is offered them too: he fills in the same customer and
	lead forms, and a district or a section is not one of anyone's records - his own records
	stay his through the rules below, which keep every record list closed. Not a document
	with a lifecycle (submittable), a child or single table, anything a company owns (it has
	a company field), anything narrowed per user by a permission query, or the people and
	setup records in NOT_REFERENCE.
	"""
	user = user or frappe.session.user
	if user == "Guest" or doctype in NOT_REFERENCE:
		return False
	if doctype in COMPANY_REFERENCE:
		return True
	try:
		meta = frappe.get_meta(doctype)
	except frappe.DoesNotExistError:
		return False
	if meta.istable or meta.issingle or meta.is_submittable or meta.has_field("company"):
		return False
	return not frappe.get_hooks("permission_query_conditions", {}).get(doctype)


def _own_company_lister(doctype):
	"""frappe.get_all, held to the user's own companies where the doctype has a company -
	what permission_query_conditions would have done (api/permissions) - or None when he
	is permitted on no company at all."""
	from a3_sola.api.permissions import get_permitted_companies

	if not frappe.get_meta(doctype).has_field("company"):
		return frappe.get_all
	companies = get_permitted_companies()
	if companies is None:
		return frappe.get_all
	if not companies:
		return None

	def lister(dt, **kwargs):
		# A narrower company scope (link_choices: the company being worked in) wins.
		kwargs.setdefault("or_filters", [["company", "in", companies], ["company", "is", "not set"]])
		return frappe.get_all(dt, **kwargs)

	return lister


def _working_company_lister(lister, doctype):
	"""`lister`, held to the company the user is working in (the one the portal's header
	names) where the doctype has a company. Permissions alone do not do it for Administrator
	or staff permitted on every company: they were offered every tenant's packages, makes
	and roof types, and a record saved with another company's was refused as a
	cross-company link."""
	if not frappe.get_meta(doctype).has_field("company"):
		return lister
	from a3_sola.api.company_defaults import current_company

	company = current_company()
	if not company:
		return lister

	def scoped(dt, **kwargs):
		return lister(dt, or_filters=[["company", "=", company], ["company", "is", "not set"]], **kwargs)

	return scoped


def link_choices(doctype, filters=None, limit=None):
	"""Options for a Link field as {value, label}, permission-checked, capped.

	The value is the record's id, because that is what the field stores; the label is its
	title, because SOL-DISCOM-00001 tells a person nothing and "KSEB" tells them
	everything. `filters` narrows the list where one field depends on another - the
	districts of the chosen state, say.
	"""
	if doctype == "User":
		# Only people who can own a record: real, enabled system users.
		filters = (filters or []) + [
			["enabled", "=", 1], ["user_type", "=", "System User"],
			["name", "not in", ["Guest", "Administrator"]],
		]
		# This company's people only (api/company_people): a tenant's own users are already
		# held to their tenant, but the site's own company's are not.
		from a3_sola.api.company_people import people

		mine = people()
		if mine is not None:
			filters.append(["name", "in", sorted(mine) or [""]])
	# Checked first rather than left to get_list: its PermissionError is caught below, but
	# the message it queues is not, and the form then reports it in place of the real error.
	# A reference list - districts, sources, DISCOMs - is offered to everyone on staff who has
	# the form open, whatever their role may read of it: what a form shows should not depend
	# on a role having been given read on each list it picks from.
	if frappe.has_permission(doctype, "read"):
		lister = frappe.get_list
	elif is_open_reference(doctype):
		lister = _own_company_lister(doctype)
		if lister is None:
			return []
	else:
		return []
	lister = _working_company_lister(lister, doctype)
	if doctype == "Solar Package":
		# Only packages ready to sell: switched on and Active. A Draft package is still being
		# checked and is offered nowhere; one already on a record still shows (the callers
		# add the current value back).
		filters = (filters or []) + [["is_active", "=", 1], ["status", "=", "Active"]]
	if doctype == "DISCOM Section":
		# Only the sections in KSEB's directory - those with a code - read as
		# "Changanassery – 4638 (Kottayam)": the code, and the district that tells apart two
		# offices the directory gives one code or one name.
		rows = lister(
			"DISCOM Section", fields=["name", "section_name", "section_code", "district"],
			filters=(filters or []) + [["section_code", "is", "set"]],
			order_by="section_name asc, district asc", limit_page_length=SECTION_CHOICE_LIMIT,
		)
		return [
			{"value": r.name, "label": "{0} \u2013 {1}{2}".format(
				r.section_name, r.section_code, " ({0})".format(r.district) if r.district else "")}
			for r in rows
		]
	if doctype == "KSEB Tariff Category" and not filters:
		# Read as "LT-I · Domestic", in the board's own order: the names alone repeat
		# (IT & ITES is both an LT and an HT category) and say nothing of the code.
		from a3_sola.api.portal_estimate import tariff_code_choices

		return tariff_code_choices()[0]
	try:
		meta = frappe.get_meta(doctype)
		title_field = meta.title_field if meta.title_field and meta.title_field != "name" else None
		fields = ["name"] + ([title_field] if title_field else [])
		rows = lister(
			doctype, fields=fields, filters=filters, order_by=title_field or "name",
			limit_page_length=limit or LINK_CHOICE_LIMIT,
		)
	except frappe.PermissionError:
		return []
	return [
		{"value": r["name"], "label": str((r.get(title_field) if title_field else None) or r["name"])}
		for r in rows
	]


#: Link fields whose options depend on another field of the same document.
#: fieldname -> (field on the linked doctype, fieldname on this document to match).
DEPENDENT_LINKS = {
	"district": ("state", "state"),
	"a3s_district": ("state", "state"),
	# A consumer's installation site and permanent address each have their own state.
	"site_district": ("state", "site_state"),
	"permanent_district": ("state", "permanent_state"),
	"discom_section": ("discom", "discom"),
	# A design estimate is offered only for the customer chosen beside it.
	"design_estimate": ("solar_consumer", "solar_consumer"),
	"solar_design_estimate": ("solar_consumer", "solar_consumer"),
}

#: Further fields of the same record a dependent Link also follows: the form reloads its list
#: when any of them changes. A section is offered only in the district of the connection
#: (`connection_district`): the form's District is an Indian District ("Ernakulam, Kerala"),
#: the section's district is its name ("Ernakulam").
DEPENDENT_ALSO = {
	"discom_section": ("district", "permanent_address_same", "permanent_district", "site_district"),
}


def connection_district(values):
	"""The Indian District the electricity connection is in. On a customer, the installation
	site's - its permanent address's when the site is the same place; on a lead or a survey,
	its District."""
	values = values or {}
	if values.get("permanent_address_same") == "No":
		return values.get("site_district")
	return values.get("permanent_district") or values.get("district")


def _also_filters(fieldname, values):
	"""The extra filters `DEPENDENT_ALSO` adds, from the record's or the form's values."""
	if fieldname != "discom_section":
		return []
	district = connection_district(values)
	if not district:
		return []
	return [["district", "=", frappe.db.get_value("Indian District", district, "district_name") or district]]


#: Link fields that start on a value named in A3 Sola Settings, as (options, fieldname): setting.
SETTINGS_DEFAULTS = {
	("DISCOM", "discom"): "default_discom",
	("Subsidy Scheme", "subsidy_scheme"): "default_subsidy_scheme",
}


def default_for(df):
	"""A Link's default where the settings name one: the DISCOM is Kerala State Electricity
	Board, the subsidy scheme PM Surya Ghar. Otherwise the field's own fixed default (an
	address starts in Kerala); a dynamic one ("__user", ":Company") is the desk's to resolve."""
	if df.fieldtype != "Link":
		return None
	setting = SETTINGS_DEFAULTS.get((df.options, df.fieldname))
	if setting:
		from a3_sola.api.company_defaults import COMPANY_DEFAULTS, company_default
		from a3_sola.api.settings import get_value

		# A company's own record (its PM Surya Ghar), not the first company's.
		if setting in COMPANY_DEFAULTS:
			return company_default(setting) or None
		return get_value(setting) or None
	default = df.get("default")
	if default and not default.startswith((":", "__")) and frappe.db.exists(df.options, default):
		return default
	return None


def link_filters(df, doc=None):
	"""Narrow a Link field's options by another field of the same record.

	A district belongs to a state and a section belongs to a DISCOM, so offering all of
	them would make the person find the right one rather than be given it.
	"""
	rule = DEPENDENT_LINKS.get(df.fieldname)
	if not rule:
		return None
	target_field, source_field = rule
	values = doc if hasattr(doc, "get") else {}
	value = values.get(source_field) if values else None
	if not value and df.get("parent"):
		# A new record starts on its source's default (an address in Kerala), so the list
		# is narrowed by it from the start.
		source_df = frappe.get_meta(df.parent).get_field(source_field)
		value = default_for(source_df) if source_df else None
	if not value and source_field == "discom":
		# A new or empty record starts on the default DISCOM, so its sections are listed.
		value = default_for(frappe._dict(fieldtype="Link", options="DISCOM", fieldname="discom"))
	filters = ([[target_field, "=", value]] if value else []) + _also_filters(df.fieldname, values)
	return filters or None


#: Link fields whose choices are not the whole doctype, by fieldname: a dotted function
#: taking the document and returning [{value, label}].
CHOICE_SOURCES = {
	# The structure BOMs of the project's package, by roof type and capacity.
	"structure_bom": "a3_sola.api.structure_bom.choices_for",
	# The project's package's bill of materials.
	"material_bom": "a3_sola.api.structure_bom.material_choices_for",
	# A customer's own contacts and addresses - not every one on the site - each address in full.
	# The dealer a lead is handed to: the dealer logins, which are not the company's people.
	("Lead", "a3s_dealer"): "a3_sola.api.leads.dealer_choices",
	# The lead's owner: the company's people, and the dealers too (for staff).
	("Lead", "lead_owner"): "a3_sola.api.leads.owner_choices",
	# A customer's dealer: the dealer logins, as a lead's.
	("Solar Consumer", "dealer"): "a3_sola.api.leads.dealer_choices",
	("Solar Consumer", "contact_person"): "a3_sola.solar_crm.doctype.solar_consumer.solar_consumer.contact_choices",
	("Solar Consumer", "installation_address"): "a3_sola.solar_crm.doctype.solar_consumer.solar_consumer.address_choices",
	("Solar Consumer", "permanent_address_record"): "a3_sola.solar_crm.doctype.solar_consumer.solar_consumer.address_choices",
}
#: Fields that start on their first choice while blank: a customer's address, its first one.
FIRST_CHOICE_DEFAULT = {("Solar Consumer", "installation_address"), ("Solar Consumer", "permanent_address_record")}


def edit_spec(df, value, doc=None):
	"""What a form needs to render one field with its current value."""
	spec = {
		"fieldname": df.fieldname,
		"label": df.label,
		"type": df.fieldtype,
		"reqd": bool(df.reqd),
		"value": "" if value is None else value,
		"input": "text",
	}
	if df.fieldtype == "Attach Image":
		spec["input"] = "image"
	elif df.fieldtype == "Attach":
		spec["input"] = "file"
		spec["file_name"] = str(value).rsplit("/", 1)[-1] if value else ""
	elif df.fieldtype == "Select":
		spec["options"] = (df.options or "").split("\n")
	elif df.fieldtype == "Link":
		spec["link_doctype"] = df.options
		rule = DEPENDENT_LINKS.get(df.fieldname)
		spec["depends_field"] = rule[1] if rule else ""
		# Other fields the list also follows (a section, the district), reloaded on change.
		spec["depends_also"] = ",".join(DEPENDENT_ALSO.get(df.fieldname, ()))
		if not value:
			value = default_for(df)
			if value:
				spec["value"] = value
		key = (doc.doctype, df.fieldname) if doc is not None else None
		source = CHOICE_SOURCES.get(key) or CHOICE_SOURCES.get(df.fieldname)
		choices = frappe.get_attr(source)(doc) if source else link_choices(df.options, filters=link_filters(df, doc))
		if not value and key in FIRST_CHOICE_DEFAULT and choices:
			value = spec["value"] = choices[0]["value"]
		# Past the limit the list is not the whole table, so offer a free-text field with
		# the fetched names as suggestions rather than a dropdown that hides the rest.
		spec["many"] = len(choices) >= LINK_CHOICE_LIMIT and df.options != "DISCOM Section"
		if value and not any(c["value"] == value for c in choices):
			choices.insert(0, {"value": value, "label": link_title(df.options, value)})
		spec["choices"] = choices
	elif df.fieldtype == "Check":
		spec["value"] = cint(value)
	elif df.fieldtype == "Date":
		spec["value"] = str(value)[:10] if value else ""
	elif df.fieldtype == "Datetime":
		spec["value"] = str(value)[:16].replace(" ", "T") if value else ""
	elif df.fieldtype in NUMERIC_TYPES:
		spec["input"] = "number"
		spec["step"] = "1" if df.fieldtype == "Int" else "any"
		# A decimal field that was never filled in reads as 0; leave the box empty so the
		# person is not asked to overtype a value nobody entered.
		if df.fieldtype != "Int" and not flt(value):
			spec["value"] = ""
	elif df.options == "Email":
		spec["input"] = "email"
	elif df.options == "Phone" or df.fieldtype == "Phone":
		spec["input"] = "tel"
	return spec


@frappe.whitelist()
def dependent_options(doctype=None, fieldname=None, value=None, also=None):
	"""The options for a dependent Link field, given what its source field now holds.

	Called when the form's source field changes - pick a state, get that state's
	districts. Only fields `DEPENDENT_LINKS` declares, so this cannot be used to list an
	arbitrary doctype, and the listing itself is permission-checked like any other.
	"""
	rule = DEPENDENT_LINKS.get(fieldname)
	if not rule:
		frappe.throw(frappe._("{0} does not depend on another field.").format(fieldname))
	df = frappe.get_meta(doctype).get_field(fieldname)
	if not df or df.fieldtype != "Link":
		frappe.throw(frappe._("{0} is not a link field.").format(fieldname))
	target_field = rule[0]
	also = frappe.parse_json(also) if also else {}
	filters = ([[target_field, "=", value]] if value else []) + _also_filters(fieldname, also if isinstance(also, dict) else {})
	return {"choices": link_choices(df.options, filters=filters or None)}


@frappe.whitelist(methods=["POST"])
def add_discom_section(discom=None, section_name=None, section_code=None, district=None, doctype=None):
	"""A KSEB section a customer's bill names that the list lacks, added from the form's
	DISCOM Section dropdown: under the DISCOM chosen beside it, with the code the list is
	keyed by. Open to whoever may create or edit the form's record (`doctype`) - the
	salesperson filling in the customer - as well as to those who keep the sections; a
	section already on file under that DISCOM by that name is the one returned.
	Returns the new option as {value, label}."""
	section_name, section_code = (section_name or "").strip(), (section_code or "").strip()
	district = (district or "").strip()
	# The form's district is an Indian District ("Thrissur, Kerala"); a section keeps its name.
	district = frappe.db.get_value("Indian District", district, "district_name") or district if district else ""
	if not (discom and frappe.db.exists("DISCOM", discom)):
		frappe.throw(frappe._("Choose the DISCOM first."))
	if not section_name or not section_code:
		frappe.throw(frappe._("Enter the section's name and its code, as the bill shows them (Section [5590]-Koovappady)."))
	if not section_code.isdigit():
		frappe.throw(frappe._("The section code is the number in the bill's brackets, such as 5590."))
	if not (frappe.has_permission("DISCOM Section", "create") or (doctype and (
			frappe.has_permission(doctype, "create") or frappe.has_permission(doctype, "write")))):
		frappe.throw(frappe._("You may not add a DISCOM Section."), frappe.PermissionError)
	# The same office is the same name under the DISCOM. Not the same code: KSEB's own directory
	# gives one code to more than one office (5589 is Paravur and Cherthala South), so a code
	# already on file must not stand in for the office the bill names.
	existing = frappe.db.get_value("DISCOM Section", {"discom": discom, "section_name": section_name}, "name")
	if existing:
		if not frappe.db.get_value("DISCOM Section", existing, "section_code"):
			frappe.db.set_value("DISCOM Section", existing, "section_code", section_code)
		name = existing
	else:
		# Sections are shared: one added here is offered to every company.
		name = frappe.get_doc({"doctype": "DISCOM Section", "section_name": section_name, "section_code": section_code,
			"discom": discom, "district": district or None}).insert(ignore_permissions=True).name
	row = frappe.db.get_value("DISCOM Section", name, ["section_name", "section_code", "district"], as_dict=True)
	return {"value": name, "label": "{0} – {1}{2}".format(
		row.section_name, row.section_code, " ({0})".format(row.district) if row.district else "")}
