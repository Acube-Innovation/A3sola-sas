# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A company's logo and letterhead artwork, uploaded on Administration > Quotation Format.

The header and footer are images on the company's own Letter Head, which its prints take as
Company > default_letter_head; either may be left out. Never another company's Letter Head,
and never the site's default."""

import io

import frappe
from frappe import _
from PIL import Image

BANDS = {"header": ("image", "source", "content"), "footer": ("footer_image", "footer_source", "footer")}
LABELS = (("logo", "Logo"), ("header", "Letterhead header"), ("footer", "Letterhead footer"))
MAX_BYTES = 5 * 1024 * 1024


def images(company):
	"""[{"kind", "label", "url"}] of what `company` prints now."""
	head = frappe.db.get_value("Company", company, "default_letter_head")
	bands = (frappe.db.get_value("Letter Head", head, ["image", "footer_image"], as_dict=True) if head else None) or {}
	urls = {"logo": frappe.db.get_value("Company", company, "company_logo"),
		"header": bands.get("image"), "footer": bands.get("footer_image")}
	return [{"kind": kind, "label": label, "url": urls[kind] or ""} for kind, label in LABELS]


def extension(content):
	"""'png' or 'jpg' of real image bytes; anything else is refused."""
	if len(content) > MAX_BYTES:
		frappe.throw(_("That file is larger than 5MB."))
	try:
		image = Image.open(io.BytesIO(content))
		kind = image.format
		image.verify()
	except Exception:
		kind = None
	if kind not in ("PNG", "JPEG"):
		frappe.throw(_("Choose a PNG or JPEG image."))
	return "png" if kind == "PNG" else "jpg"


def _letter_head(company):
	"""`company`'s own Letter Head, made (with the artwork it prints now) if it has none."""
	current = frappe.db.get_value("Company", company, "default_letter_head")
	row = frappe.db.get_value("Letter Head", current, ["company", "image", "footer_image"], as_dict=True) if current else None
	if row and (row.company == company or (not row.company and current == company)):
		return frappe.get_doc("Letter Head", current)
	name = company if not frappe.db.exists("Letter Head", company) else "{0} - Letterhead".format(company)
	if frappe.db.exists("Letter Head", name):
		doc = frappe.get_doc("Letter Head", name)
		if doc.get("company") != company:
			frappe.throw(_("The letterhead {0} belongs to another company.").format(name), frappe.PermissionError)
		return doc
	doc = frappe.new_doc("Letter Head")
	doc.update({"letter_head_name": name, "company": company})
	if row and row.company in (None, "", company):
		doc.update({"image": row.image, "footer_image": row.footer_image})
	return doc


def _set_band(company, kind, url):
	from a3_sola.api.print_formats import FIELD as FORMATS
	from a3_sola.api.quotation_format import LAYOUTS

	field, source, html = BANDS[kind]
	doc = _letter_head(company)
	was_default = not doc.is_new() and doc.is_default
	doc.set(field, url)
	# "Image" builds the HTML from the file; with no file there is none to build.
	for f, s, h in BANDS.values():
		doc.set(s, "Image" if doc.get(f) else "HTML")
		if not doc.get(f):
			doc.set(h, "")
	doc.flags.ignore_permissions = True
	doc.save()
	if doc.is_default and not was_default:
		# Frappe makes the first Letter Head the site's: a tenant's never is.
		frappe.db.set_value("Letter Head", doc.name, "is_default", 0)
		frappe.defaults.clear_default("letter_head", doc.name)
	frappe.db.set_value("Company", company, "default_letter_head", doc.name)
	# A print format row's own letterhead would hide the upload.
	frappe.db.set_value("Company Print Format", {"parent": company, "parenttype": "Company", "parentfield": FORMATS,
		"print_format": ["in", [p for layout in LAYOUTS.values() for p in layout.values()]]}, "print_letter_head", doc.name)
	return doc.name


def _set(company, kind, url):
	if kind == "logo":
		frappe.db.set_value("Company", company, "company_logo", url)
	else:
		_set_band(company, kind, url)


@frappe.whitelist(methods=["POST"])
def upload(kind):
	from a3_sola.api.quotation_format import _session_company

	company = _session_company()
	if kind != "logo" and kind not in BANDS:
		frappe.throw(_("Choose what you are uploading."))
	sent = (frappe.request.files or {}).get("file") if frappe.request else None
	if not sent:
		frappe.throw(_("No file was sent."))
	content = sent.stream.read(MAX_BYTES + 1)
	file = frappe.get_doc({"doctype": "File", "content": content, "is_private": 0,
		"file_name": "{0}-{1}.{2}".format(kind, frappe.generate_hash(length=10), extension(content)),
		"attached_to_doctype": "Company", "attached_to_name": company}).insert(ignore_permissions=True)
	_set(company, kind, file.file_url)
	return images(company)


@frappe.whitelist(methods=["POST"])
def remove(kind):
	from a3_sola.api.quotation_format import _session_company

	company = _session_company()
	if kind != "logo" and kind not in BANDS:
		frappe.throw(_("Choose what you are removing."))
	_set(company, kind, "")
	return images(company)
