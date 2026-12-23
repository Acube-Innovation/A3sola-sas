# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A stores or accounts document as a PDF, from the portal's record page (View PDF / Export PDF).

Printed in ERPNext's own standard format on the company letterhead. The read check is the
document's own, so company scoping and roles apply as they do to the page itself.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint

#: slug -> doctype of the pages that show the buttons (www/a3solaportal/collections.PDF_SLUGS).
DOCTYPES = (
	"Material Request", "Purchase Order", "Purchase Receipt", "Delivery Note", "Stock Entry",
	"Journal Entry", "Sales Invoice", "Purchase Invoice", "Payment Entry",
)


@frappe.whitelist(methods=["GET"])
def pdf(doctype, name, view=0):
	"""`name` as a PDF to save, or with `view` opened in the browser."""
	from frappe.utils.pdf import get_pdf

	if doctype not in DOCTYPES:
		frappe.throw(_("{0} has no PDF here.").format(_(doctype)), frappe.PermissionError)
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	frappe.local.response.filename = "{0}.pdf".format(doc.name)
	# The document's own company letterhead, or plain paper: left alone, Frappe puts the site's
	# default (another company's) on every document.
	head = frappe.db.get_value("Company", doc.get("company"), "default_letter_head") if doc.get("company") else None
	html = frappe.get_print(doctype, doc.name, doc=doc, letterhead=head, no_letterhead=0 if head else 1)
	# Item tables are wide: landscape keeps their last columns on the page.
	options = {"orientation": "Landscape"} if doc.meta.get_field("items") else None
	# An image with no file behind it (the print format's logo of a company with none: src="None")
	# is dropped first; wkhtmltopdf refuses the whole page for one it cannot load.
	html = re.sub(r"<img\b[^>]*\bsrc=[\"'](?:|None|null|undefined)[\"'][^>]*>", "", html)
	try:
		content = get_pdf(html, options)
	except (frappe.ValidationError, BrokenPipeError):
		# wkhtmltopdf refuses a page with one image it cannot load (an item picture whose file
		# is gone); a PDF without its pictures beats none. shortcut: drops the logo too, when a picture is broken.
		# BrokenPipeError: Frappe prints the page before raising when the server's stdout is closed.
		content = get_pdf(re.sub(r"<img\b[^>]*>", "", html), options)
	frappe.local.response.filecontent = content
	frappe.local.response.type = "pdf" if cint(view) else "download"
