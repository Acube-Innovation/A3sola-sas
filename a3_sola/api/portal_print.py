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


#: The portal's look on ERPNext's standard print (wkhtmltopdf: no flex or grid): a quiet orange-ruled
#: heading, small grey labels over dark values, a soft table, and spacing tight enough that a
#: one-page document stays on one page.
STYLE = """<style>
body, .print-format { font-family: Helvetica, Arial, sans-serif; color: #1f2a44; }
.print-format { font-size: 11px; }
.print-heading { border-bottom: 2px solid #f59a23; padding-bottom: 8px; margin-bottom: 14px; }
.print-heading h2 { text-align: left !important; font-size: 21px; margin: 0; color: #1f2a44; }
.print-heading .sub-heading { display: block; margin-top: 3px; font-size: 12px; font-weight: bold; color: #f59a23; }
.page-break { page-break-after: auto !important; }
.section-break { margin-bottom: 6px; }
.data-field { margin-bottom: 5px; }
.data-field label { font-size: 8.5px; font-weight: bold; text-transform: uppercase; letter-spacing: .05em; color: #6b7280; margin: 0; }
.data-field .value { font-size: 11.5px; color: #1f2a44; }
.important .value { font-size: 14px; font-weight: bold; }
table.table { border-collapse: collapse; width: 100%; margin: 8px 0 10px; }
table.table th { background: #fff3e3 !important; color: #1f2a44; font-size: 9.5px; text-transform: uppercase; letter-spacing: .03em; border: 1px solid #f3dcbc !important; border-bottom: 2px solid #f59a23 !important; padding: 6px 7px !important; }
table.table td { border: 1px solid #e5e7eb !important; padding: 6px 7px !important; font-size: 11px; }
table.table tbody tr:nth-child(even) td { background: #fafbfd; }
.print-format .text-right .value, .print-format .text-right { white-space: nowrap; }
</style>"""


#: A section with nothing in it (no field of it has a value): ERPNext still prints its row, and a
#: few of them push the end of a one-page document onto blank pages.
EMPTY_SECTION = re.compile(r'<div class="row section-break"[^>]*>(?:\s*<div class="col-xs-\d+ column-break">\s*</div>)+\s*</div>')


def style(html):
	"""`html` with its empty sections dropped and the portal's print style added to its head."""
	html = EMPTY_SECTION.sub("", html)
	return html.replace("</head>", STYLE + "</head>", 1) if "</head>" in html else STYLE + html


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
	html = style(html)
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
