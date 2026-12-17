# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Runtime naming-series prefixes.

Every transaction series in this app reads its prefix from A3 Sola Settings at autoname
time, so a tenant can rebrand a prefix without a code change and without a migration.
"""

import frappe
from frappe.model.naming import make_autoname

from a3_sola.api.settings import get_value


def set_name(doc, prefix_field, pattern=".YYYY.-.#####", fallback=""):
	"""Name `doc` from the prefix held in A3 Sola Settings.

	Args:
	        doc: the document being named.
	        prefix_field: the fieldname on A3 Sola Settings holding the prefix.
	        pattern: the series suffix appended to the prefix.
	        fallback: prefix used when Settings has no value (fresh install, tests).
	"""
	prefix = get_value(prefix_field) or fallback
	if not prefix:
		frappe.throw(
			frappe._("Naming prefix {0} is not set in A3 Sola Settings.").format(
				frappe.bold(prefix_field)
			)
		)
	doc.name = make_autoname(with_company(f"{prefix}-{pattern}", doc), doc=doc)
	return doc.name


def company_abbr(doc):
	"""The abbreviation `doc`'s company numbers its records with ("PRIM"); none for the home
	company, whose series stay as they always were, nor for a record of no company."""
	from a3_sola.api.company_defaults import home_company

	home = home_company()
	company = doc.get("company") or doc.get("a3s_company")
	if not company or company == home:
		# Often only the default yet: the company is copied from a linked record in validate.
		company = _linked_company(doc, home)
	if not company or company == home:
		return ""
	return (frappe.get_cached_value("Company", company, "abbr") or "").strip()


def _linked_company(doc, home):
	"""The first company other than `home` among the records `doc` links to: a task's
	installation, an estimate's consumer. Many records copy it from there only in validate,
	after naming, and until then hold the site default (the home company)."""
	for df in doc.meta.get_link_fields():
		value = doc.get(df.fieldname)
		if value and df.options != "Company" and frappe.get_meta(df.options).has_field("company"):
			company = frappe.db.get_value(df.options, value, "company")
			if company and company != home:
				return company
	return None


def with_company(series, doc):
	"""`series` with `doc`'s company abbreviation after its prefix, so each company counts on
	its own: "SAL-QTN-.YYYY.-" -> "SAL-QTN-PRIM-.YYYY.-", "HR-EMP-" -> "HR-EMP-PRIM-"."""
	abbr = company_abbr(doc)
	if not abbr:
		return series
	cut = series.find(".")
	head, tail = (series, "") if cut < 0 else (series[:cut], series[cut:])
	return f"{head.rstrip('-')}-{abbr}-{tail}"


def company_series(doc, method=None):
	"""doc_events["*"].autoname: a record numbered by its naming series is numbered in its
	company's own series. A record its controller has already named (a Customer by its name)
	is left alone."""
	autoname = (frappe.get_meta(doc.doctype).autoname or "").strip()
	if doc.name or not company_abbr(doc):
		return
	if "#" in autoname and not autoname.startswith(("naming_series:", "format:", "field:")):
		# A series written on the doctype itself: "SOL-SDC-.YYYY.-.#####".
		doc.name = make_autoname(with_company(autoname, doc), "", doc)
		return
	if not autoname.startswith("naming_series:"):
		return
	from frappe.model.naming import get_default_naming_series

	doc.naming_series = doc.get("naming_series") or get_default_naming_series(doc.doctype)
	if not doc.naming_series:
		return
	doc.name = make_autoname(with_company(doc.naming_series, doc) + ".#####", "", doc)
