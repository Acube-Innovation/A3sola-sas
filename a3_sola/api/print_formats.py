# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Which print format a company's document prints in.

Each company lists its formats per document type on Company > Print Formats; the Default
row is the one its PDFs use. A document type the company lists nothing for prints in the
app's own format (the caller's `fallback`), so a new tenant needs no setup.
"""

import frappe
from frappe import _

FIELD = "a3s_print_formats"


def company_rows(company, doctype):
	"""The company's (print_format, is_default) rows for `doctype`, in their order."""
	if not company:
		return []
	return frappe.get_all("Company Print Format", filters={"parent": company, "parenttype": "Company",
		"parentfield": FIELD, "document_type": doctype}, fields=["print_format", "is_default"], order_by="idx asc")


def formats_for(company, doctype, fallback=()):
	"""The print formats `company` may print `doctype` in, its default first; `fallback`
	(the app's own list) when it lists none."""
	rows = company_rows(company, doctype)
	if not rows:
		return list(fallback)
	return [r.print_format for r in rows if r.is_default] + [r.print_format for r in rows if not r.is_default]


def print_format_for(doc, fallback=None, requested=None):
	"""The print format `doc` prints in: `requested` when its company allows it, else its
	company's default for the doctype, else `fallback`."""
	rows = company_rows(doc.get("company"), doc.doctype)
	if requested:
		if rows and requested not in {r.print_format for r in rows}:
			# Another company's format must not print this company's document.
			frappe.throw(_("{0} is not a print format of {1} for {2}.").format(requested, doc.company, _(doc.doctype)))
		return requested
	default = next((r.print_format for r in rows if r.is_default), None) or (rows[0].print_format if rows else None)
	return default or fallback


def printing_format():
	"""The print format being rendered: `format` under frappe.get_print and /printview,
	`print_format` under the desk's print preview (printview.get_html_and_style)."""
	name = frappe.form_dict.get("format") or frappe.form_dict.get("print_format")
	return name if isinstance(name, str) else getattr(name, "name", None)


# Not "letter_head": Frappe fills a field of that name with the site's default letter head.
def letter_head_for(doc, print_format=None):
	"""The letterhead `doc` prints on in `print_format` (default: the one being rendered):
	its company's Print Formats row's, else None - the company's default letter head."""
	print_format = print_format or printing_format()
	if not print_format or not doc.get("company"):
		return None
	return frappe.db.get_value("Company Print Format", {"parent": doc.company, "parenttype": "Company",
		"parentfield": FIELD, "document_type": doc.doctype, "print_format": print_format}, "print_letter_head")


def validate_company(doc):
	"""Company.validate: each row's format prints its document type, and one default per type."""
	defaults = {}
	for row in doc.get(FIELD) or []:
		doc_type = frappe.db.get_value("Print Format", row.print_format, "doc_type")
		if doc_type != row.document_type:
			frappe.throw(_("Print Formats row {0}: {1} prints {2}, not {3}.").format(
				row.idx, frappe.bold(row.print_format), doc_type or _("nothing"), row.document_type), title=_("Wrong Print Format"))
		if row.is_default:
			if row.document_type in defaults:
				frappe.throw(_("Print Formats: {0} has two defaults (rows {1} and {2}). Tick one.").format(
					frappe.bold(row.document_type), defaults[row.document_type], row.idx), title=_("Two Defaults"))
			defaults[row.document_type] = row.idx
