# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The document engine.

A single residential job produces, by hand today, a consumer-vendor agreement, a national
portal application, a vendor feasibility report and EHS checklist, a bank covering letter,
three DISCOM annexures, a covering letter to the Assistant Engineer, a net meter request, a
testing checklist, a stamp-paper net metering agreement, a completion report, a second bank
covering letter and a refund request.

Every one of them restates the same twenty facts, and a single transcription error in a
consumer number costs a portal rejection or a payment sent to the wrong account. So there
is ONE context builder: the consumer number on the bank letter and the consumer number on
the DISCOM annexure cannot differ, because they are the same value.

Never scrape, log in to, or automate a government portal. These documents are prepared for
a human to submit.
"""

import re

import frappe
from frappe import _
from frappe.utils import flt, get_link_to_form, now_datetime

from a3_sola.api.settings import get_value
from a3_sola.solar_crm.doctype.solar_package.solar_package import (
	default_inverter,
	default_module,
)


# --------------------------------------------------------------------- resolution
def resolve_template_set(installation):
	"""Pick the document set by scheme, DISCOM and company."""
	filters = {"is_active": 1, "company": installation.company}
	sets = frappe.get_all(
		"Document Template Set",
		filters=filters,
		fields=["name", "applicable_scheme", "applicable_discom", "is_default"],
	)
	if not sets:
		return None

	def score(row):
		points = 0
		if installation.subsidy_scheme and row.applicable_scheme == installation.subsidy_scheme:
			points += 4
		elif row.applicable_scheme:
			points -= 10
		if installation.discom and row.applicable_discom == installation.discom:
			points += 2
		if row.is_default:
			points += 1
		return points

	best = max(sets, key=score)
	if score(best) < 0:
		best = next((s for s in sets if s.is_default), None)
	return best.name if best else None


# ------------------------------------------------------------------- the context
def _quotation_doc(inst):
	from a3_sola.api.loan_print import quotation_doc

	return quotation_doc(inst)


def get_document_context(installation, template=None, source=None):
	"""Assemble ONE context dict for every template.

	This is the whole point of the engine. A field is resolved once here, so the same
	value reaches every document that prints it. `source` is the task document a template
	is being generated from, when there is one; templates reach it as `task`.
	"""
	inst = (
		frappe.get_doc("Solar Installation", installation)
		if isinstance(installation, str)
		else installation
	)
	consumer = frappe.get_doc("Solar Consumer", inst.solar_consumer)
	company = frappe.get_doc("Company", inst.company)
	settings = frappe.get_cached_doc("A3 Sola Settings")

	estimate = (
		frappe.get_doc("Solar Design Estimate", inst.solar_design_estimate)
		if inst.solar_design_estimate
		else None
	)
	survey = None
	if estimate and estimate.site_survey:
		survey = frappe.get_doc("Site Survey", estimate.site_survey)
	package = frappe.get_doc("Solar Package", inst.solar_package) if inst.solar_package else None
	section = (
		frappe.get_doc("DISCOM Section", inst.discom_section) if inst.discom_section else None
	)
	address = (
		frappe.get_doc("Address", inst.installation_address) if inst.installation_address else None
	)

	loan = None
	if inst.loan_application:
		loan = frappe.get_doc("Loan Application", inst.loan_application)
	commissioning = frappe.db.get_value(
		"Commissioning Report", {"solar_installation": inst.name, "docstatus": 1}, "name"
	)
	commissioning = frappe.get_doc("Commissioning Report", commissioning) if commissioning else None
	agreement = frappe.db.get_value(
		"Solar Agreement", {"solar_installation": inst.name, "docstatus": 1}, "name"
	) or frappe.db.get_value(
		"Solar Agreement", {"solar_installation": inst.name, "docstatus": 0}, "name", order_by="creation desc"
	)
	agreement = frappe.get_doc("Solar Agreement", agreement) if agreement else None
	task = (
		frappe.get_doc(source[0], source[1]) if source and source[0] and source[1] else None
	)
	# A bank document generated or printed from its loan application reads that application,
	# draft or not - the job only links its loan once the application is submitted.
	if task and task.doctype == "Loan Application":
		loan = task
	contractor = None
	if task and task.get("solar_contractor"):
		contractor = frappe.get_doc("Solar Contractor", task.solar_contractor)
	from a3_sola.api.serials import get_completion_report_data

	completion_data = frappe._dict(get_completion_report_data(inst.name))
	# A dispatch notice carries its own serial snapshot: what was actually sent to site.
	if task and task.doctype == "Material Dispatch Notice" and task.get("serials"):
		completion_data.module_serial_numbers = [r.serial_no for r in task.serials if r.component_type == "Module"]
		completion_data.module_count = len(completion_data.module_serial_numbers)
		inverters = [r.serial_no for r in task.serials if r.component_type == "Inverter"]
		completion_data.inverter_serial_number = inverters[0] if inverters else completion_data.inverter_serial_number
		completion_data.inverter_serial_numbers = inverters or completion_data.inverter_serial_numbers

	# The module and inverter specs moved off the package onto its option tables. Document
	# templates are data - a tenant may have edited theirs - so `package.module_wattage` and
	# friends are put back on the in-memory copy rather than rewriting everyone's Jinja.
	# Nothing is saved; `package_module` and `package_inverter` are there for new templates.
	package_module = default_module(package) if package else None
	package_inverter = default_inverter(package) if package else None
	if package:
		for field in ("module_specification", "module_make", "module_alternate_makes",
		              "module_wattage", "module_count"):
			package.set(field, package_module.get(field) if package_module else None)
		for source, legacy in (
			("inverter_specification", "inverter_1_specification"),
			("inverter_make", "inverter_1_make"),
			("inverter_capacity_kw", "inverter_1_capacity_kw"),
			("inverter_count", "inverter_1_count"),
		):
			package.set(legacy, package_inverter.get(source) if package_inverter else None)
		package.set("cost_option_1", package_inverter.get("cost") if package_inverter else None)

	code = getattr(template, "template_code", None) if template is not None else None

	def wants(*codes):
		return code is None or code in codes

	from a3_sola.api import billing, materials, om

	return frappe._dict(
		{
			"installation": inst,
			"consumer": consumer,
			"warranty": om.warranty_terms_for(inst),
			"contacts": _support_contacts(inst.company),
			"google_review_url": frappe.db.get_value("Company", inst.company, "google_review_url"),
			"bom_items": materials.bom_lines(inst) if wants("BOM-SUMMARY", "CUST-HANDOVER-PACK") else [],
			"statement": billing.customer_statement(inst) if wants("CUSTOMER-STATEMENT") else None,
			"meter": _meter_details(inst),
			"work_orders": _work_orders(inst),
			"package_module": package_module,
			"package_inverter": package_inverter,
			"company": company,
			"settings": settings,
			"estimate": estimate,
			"survey": survey,
			"package": package,
			"section": section,
			"address": address,
			# On the printed copy only: the sanction number, the Jan Samarth digital sanction's until
			# the bank's own is entered (sanction_number).
			"loan": _printed_loan(loan, inst),
			"commissioning": commissioning,
			"agreement": agreement,
			"task": task,
			"source": task,
			"contractor": contractor,
			"completion_data": completion_data,
			"template": template,
			"today": frappe.utils.formatdate(frappe.utils.today(), "dd-MM-yyyy"),
			"discom_name": frappe.db.get_value("DISCOM", inst.discom, "discom_name") if inst.discom else "",
			"discom_short": _initials(frappe.db.get_value("DISCOM", inst.discom, "discom_name") if inst.discom else ""),
			"image_src": image_src,
			"address_text": _address_text(address),
			"party_address": _party_address(address, inst),
			"bank_proposal": bank_proposal(inst, survey, section) if wants("BANK-PROJECT-PROPOSAL") else None,
			# The job's quotation, else one priced from its design estimate (loan_print.quotation_doc).
			"quotation_doc": _quotation_doc(inst) if wants("BANK-QUOTATION") else None,
			"serials": serial_rows(inst),
			"module_serials": [r.serial_no for r in inst.serials if r.component_type == "Module"],
			"inverter_serials": [r.serial_no for r in inst.serials if r.component_type == "Inverter"],
			"ehs": ehs_rows(survey),
			"fmt_money": lambda v: frappe.utils.fmt_money(flt(v), currency="INR"),
		}
	)


def _support_contacts(company):
	return frappe.get_all(
		"Company Support Contact",
		filters={"parent": company, "parenttype": "Company"},
		fields=["contact_type", "person_name", "designation", "mobile_no", "email_id", "available_hours", "display_order"],
		order_by="display_order asc, idx asc",
		ignore_permissions=True,
	)


def _meter_details(inst):
	"""The net meter, from the completed meter task."""
	row = frappe.db.get_value(
		"Installation Task",
		{"solar_installation": inst.name, "task_code": "MTR", "docstatus": 1},
		["meter_source", "meter_make", "meter_model", "meter_serial", "meter_received_on"],
		as_dict=True,
	)
	return row or frappe._dict()


def _work_orders(inst):
	return frappe.get_all(
		"Installation Work Order",
		filters={"solar_installation": inst.name, "docstatus": 1},
		fields=["name", "work_order_kind", "work_order_type", "planned_start_date", "actual_end_date", "status", "solar_contractor"],
		order_by="planned_start_date asc, creation asc",
		ignore_permissions=True,
	)


def _initials(name):
	"""A DISCOM as its documents name it: "Kerala State Electricity Board" is KSEB."""
	words = [w for w in (name or "").replace("-", " ").split() if w.lower() not in ("of", "and", "the")]
	return "".join(w[0] for w in words).upper() if len(words) > 1 else (name or "")


def image_src(file_url):
	"""An attached image as a data URI, so a PDF carries it whatever the file's privacy and
	without wkhtmltopdf fetching it over HTTP. "" when there is no such file."""
	import base64
	import mimetypes

	if not file_url:
		return ""
	name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not name:
		return ""
	content = frappe.get_doc("File", name).get_content()
	if isinstance(content, str):
		content = content.encode()
	mime = mimetypes.guess_type(file_url)[0] or "image/png"
	return f"data:{mime};base64,{base64.b64encode(content).decode()}"


#: Documents printed on the letterhead, each a single page as its Word original is.
LETTERHEAD_TEMPLATES = ("BANK-COVERING-LOAN", "BANK-VENDOR-FEASIBILITY", "BANK-COVERING-COMPLETION")
#: Documents on the letterhead that run on over pages - the band on every page.
LETTERHEAD_FLOW_TEMPLATES = ("BANK-EHS-CHECKLIST", "BANK-PROJECT-PROPOSAL", "BANK-QUOTATION", "BANK-COMPLETION-REPORT")
#: All of them are the bank's and PM Surya Ghar's, in the registered vendor's (RIM) format, on
#: RIM's letterhead. Everything else on a letterhead - the proposals, quotations and estimates
#: to the customer - is on Renewcore's, the company's default.
RIM_TEMPLATES = LETTERHEAD_TEMPLATES + LETTERHEAD_FLOW_TEMPLATES
RIM_LETTER_HEAD = "RIM Projects Pvt. Ltd."


def rim_letter_head(company=None):
	"""The letterhead the RIM-format documents print on: A3 Sola Settings' RIM Documents Letter
	Head, else RIM Projects' own; None (the company's default) when neither is set up.

	RIM is one company's registered vendor, and its letterhead that company's. Another company's
	documents print on that company's own default letterhead (None here), never on RIM's."""
	head = get_value("vendor_letter_head")
	if not (head and frappe.db.exists("Letter Head", head)):
		head = RIM_LETTER_HEAD if frappe.db.exists("Letter Head", RIM_LETTER_HEAD) else None
	return own_letter_head(head, company)


def own_letter_head(head, company):
	"""`head` when `company` may print on it, else None (the company's own default): a letterhead
	that belongs to another company is never used for this one's documents."""
	if head and company:
		owner = frappe.db.get_value("Letter Head", head, "company")
		if owner and owner != company:
			return None
	return head


def bank_proposal_cover(inst, context):
	"""The RIM project proposal's cover: for the customer, at his district, its number and date."""
	consumer, section = context.get("consumer"), context.get("section")
	return rim_cover("SOLAR PROJECT PROPOSAL", (consumer.get("consumer_name") if consumer else "") or inst.get("consumer_name"),
		(section.get("district") if section else "") or "", inst.get("solar_proposal") or inst.name, context.get("today"))


def app_image(path):
	"""An image shipped with the app (under public/) as a data URI, for a PDF."""
	import base64
	import mimetypes

	full = frappe.get_app_path("a3_sola", "public", *path.split("/"))
	with open(full, "rb") as f:
		content = f.read()
	return f"data:{mimetypes.guess_type(full)[0] or 'image/png'};base64,{base64.b64encode(content).decode()}"


def rim_cover(title, customer, place, number, date):
	"""The cover page of a RIM-format document, as its Word original has it: the blue band
	across the top, no letterhead, the title, who it is for, and its number and date."""
	from frappe.utils import escape_html as e

	return f"""<div style="font-family: Calibri, Carlito, 'Segoe UI', Arial, sans-serif; color: #1f3864; text-align: center;">
	<img src="{app_image('images/letterhead/rim-cover-band.png')}" style="display:block; width:210mm;">
	<div style="margin-top: 22mm; font-size: 28pt; font-weight: bold; color: #1f3864;">{e(title)}</div>
	<div style="margin-top: 38mm; font-size: 22pt; color: #1f3864;">For</div>
	<div style="font-size: 22pt; font-weight: bold; color: #002060;">{e((customer or "").upper())}</div>
	<div style="font-size: 22pt; color: #002060;">{e((place or "").upper())}</div>
	<div style="margin-top: 14mm; font-size: 13pt; color: #002060;">No. {e(number or "")}</div>
	<div style="font-size: 13pt; color: #002060;">Date &ndash; {e(date or "")}</div>
</div>"""


#: In a letterhead document of one sheet, what follows this runs on over as many letterhead
#: pages as it takes (the vendor feasibility report's EHS checklist, its page 2 on).
FLOW_BREAK = '<div class="a3s-flow-break"></div>'


def letterhead_pages_pdf(pages, company, signed=True, letter_head=None):
	"""Each of `pages` as one letterhead sheet (letterhead_pdf) - a page holding FLOW_BREAK as
	its sheet up to the break, then the rest run on (letterhead_flow_pdf)."""
	from io import BytesIO

	from pypdf import PdfReader, PdfWriter

	pages = [pages] if isinstance(pages, str) else pages
	if not any(FLOW_BREAK in page for page in pages):
		return letterhead_pdf(pages, company, signed=signed, letter_head=letter_head)
	out = PdfWriter()
	for page in pages:
		sheet, rest = page.split(FLOW_BREAK, 1) if FLOW_BREAK in page else (page, "")
		parts = [letterhead_pdf([sheet], company, signed=signed, letter_head=letter_head)]
		if rest.strip():
			parts.append(letterhead_flow_pdf(rest, company, signed=signed, letter_head=letter_head))
		for part in parts:
			for pdf_page in PdfReader(BytesIO(part)).pages:
				out.add_page(pdf_page)
	buf = BytesIO()
	out.write(buf)
	return buf.getvalue()


def letterhead_flow_pdf(html, company, signed=True, letter_head=None, cover=None):
	"""`html` run on over as many A4 pages as it takes, each on the company letterhead.

	The text is laid out with room left for the letterhead's bands, and each page is then
	put over a copy of the bare letterhead sheet - so the bands are on every page whatever
	the server's wkhtmltopdf can or cannot repeat."""
	from io import BytesIO

	from frappe.utils.pdf import get_pdf
	from pypdf import PdfReader, PdfWriter

	zoom = 1 if _patched_wkhtmltopdf() else 1.3046
	top, bottom = letterhead_margins(company, letter_head)
	content = get_pdf(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
	.print-format {{ margin-top: {top}mm; margin-bottom: {bottom}mm; margin-left: 17.5mm; margin-right: 20mm; }}
	body {{ margin: 0; zoom: {zoom}; font-family: "Book Antiqua", "Palatino Linotype", Palatino, serif;
		font-size: 11pt; line-height: 1.4; color: #000; }}
	p {{ margin: 0 0 5pt; }}
	table {{ border-collapse: collapse; }}
	thead {{ display: table-header-group; }}
	tr {{ page-break-inside: avoid; }}
	.a3s-page-break {{ page-break-before: always; }}
	{"" if signed else ".a3s-sign { visibility: hidden; }"}
	</style></head><body>{html}</body></html>""")
	sheet = letterhead_pdf([""], company, letter_head=letter_head)
	out = PdfWriter()
	# A cover of its own, edge to edge and off the letterhead (rim_cover), ahead of the pages.
	if cover:
		for page in PdfReader(BytesIO(letterhead_pdf([cover], company, letterhead=False, margins="0"))).pages:
			out.add_page(page)
	for page in PdfReader(BytesIO(content)).pages:
		base = PdfReader(BytesIO(sheet)).pages[0]
		base.merge_page(page)
		out.add_page(base)
	buf = BytesIO()
	out.write(buf)
	return buf.getvalue()


#: Documents the bank takes as one sheet: on the letterhead, run smaller until they fit one page.
ONE_PAGE_TEMPLATES = ("BANK-COMPLETION-REPORT",)
#: The scales tried, largest first; the smallest is kept even if it still runs over.
ONE_PAGE_SCALES = (1, 0.92, 0.85, 0.78, 0.72, 0.66, 0.6)


def one_page_flow_pdf(html, company, signed=True, letter_head=None):
	"""`html` on the letterhead as letterhead_flow_pdf lays it out, at the largest of
	ONE_PAGE_SCALES that keeps it to one page - a long serial list shrinks it further."""
	from io import BytesIO

	from pypdf import PdfReader

	content = None
	for scale in ONE_PAGE_SCALES:
		body = html if scale == 1 else f'<div style="zoom:{scale}">{html}</div>'
		content = letterhead_flow_pdf(body, company, signed=signed, letter_head=letter_head)
		if len(PdfReader(BytesIO(content)).pages) <= 1:
			break
	return content


#: Text keeps this far (mm) from a letterhead's header and footer bands.
BAND_GAP_MM = (8, 5)
#: A footer image taller than this (mm across A4) is a watermark the text runs over, as
#: RIM's is - not a band to keep clear of; such a letterhead keeps this much at the foot.
WATERMARK_MM, WATERMARK_FOOT_MM = 60, 27


def letterhead_margins(company, letter_head=None):
	"""(top, bottom) in mm that text on the company's letterhead keeps clear: the header and
	footer images' heights when drawn across the A4 width, plus BAND_GAP_MM. Without a
	letterhead, 25mm and 20mm."""
	head = letter_head or (frappe.db.get_value("Company", company, "default_letter_head") if company else None)
	images = frappe.db.get_value("Letter Head", head, ["image", "footer_image"], as_dict=True) if head else None
	header = _image_height_mm(images.image) if images else 0
	footer = _image_height_mm(images.footer_image) if images else 0
	top = round(header + BAND_GAP_MM[0], 1) if header else 25
	if footer > WATERMARK_MM:
		bottom = WATERMARK_FOOT_MM
	else:
		bottom = round(footer + BAND_GAP_MM[1], 1) if footer else 20
	return top, bottom


def _image_height_mm(file_url, width_mm=210):
	"""How tall (mm) an attached image is drawn `width_mm` wide; 0 when it cannot be read."""
	from io import BytesIO

	from PIL import Image

	name = frappe.db.get_value("File", {"file_url": file_url}, "name") if file_url else None
	if not name:
		return 0
	try:
		content = frappe.get_doc("File", name).get_content()
		width, height = Image.open(BytesIO(content if isinstance(content, bytes) else content.encode())).size
	except Exception:
		return 0
	return width_mm * height / width if width else 0


#: Characters a file name cannot carry on Windows, macOS or in a URL path.
_UNSAFE = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def customer_file_name(customer, document, ext="pdf"):
	""""<Customer> - <Document>.<ext>": every document a job downloads or files - generated,
	printed or uploaded - is named for its customer first, so a folder of them sorts and reads by
	customer. Characters a file name cannot hold become spaces; either part may be missing."""
	parts = [" ".join(_UNSAFE.sub(" ", str(p or "")).split()) for p in (customer, document)]
	stem = " - ".join(p for p in parts if p) or "Document"
	ext = (ext or "").lstrip(".")
	return f"{stem}.{ext}" if ext else stem


def job_customer(installation):
	"""The customer a job (a Solar Installation, or its name) is for, by name."""
	if not installation:
		return ""
	if isinstance(installation, str):
		return frappe.db.get_value("Solar Installation", installation, "consumer_name") or installation
	return installation.get("consumer_name") or installation.name


def letterhead_pdf(pages, company, signed=True, letterhead=True, margins=None, letter_head=None):
	"""Each of `pages` (HTML, or one string) as an A4 sheet on the company's letterhead - or,
	with `letterhead=False`, on plain paper inside `margins` (CSS padding, Word's).

	Unsigned, the signature and seal (`.a3s-sign`) are left out but keep their space, to be
	signed and stamped by hand.

	A sheet is drawn whole - the letterhead's header image across the top edge, its footer
	image across the bottom, the text between, in Word's margins - rather than through
	wkhtmltopdf's header and footer, which its unpatched builds cannot draw at all. Those
	builds also lay out at 0.767 of true size, so the sheet is scaled back up there.
	"""
	from frappe.utils.pdf import get_pdf

	if isinstance(pages, str):
		pages = [pages]
	# A named `letter_head` (a document printed on another firm's paper), else the company's.
	head = (letter_head or (frappe.db.get_value("Company", company, "default_letter_head") if company else None)) if letterhead else None
	images = frappe.db.get_value("Letter Head", head, ["image", "footer_image"], as_dict=True) if head else None
	header = image_src(images.image) if images else ""
	footer = image_src(images.footer_image) if images else ""
	sheets = "".join(
		'<div class="a3s-sheet">'
		+ (f'<img class="a3s-sheet__head" src="{header}">' if header else "")
		+ f'<div class="a3s-letter">{page}</div>'
		+ (f'<img class="a3s-sheet__foot" src="{footer}">' if footer else "")
		+ "</div>"
		for page in pages
	)
	zoom = 1 if _patched_wkhtmltopdf() else 1.3046
	# Margins through `.print-format`: get_pdf lets the page's own CSS override its options.
	# WebKit takes fontconfig's fallback for the first family it cannot find, so Book
	# Antiqua is named first only where the server has it.
	html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
	.print-format {{ margin-top: 0mm; margin-bottom: 0mm; margin-left: 0mm; margin-right: 0mm; }}
	body {{ margin: 0; zoom: {zoom}; }}
	.a3s-sheet {{ position: relative; width: 210mm; height: 296.5mm; overflow: hidden; page-break-after: always; }}
	.a3s-sheet:last-child {{ page-break-after: auto; }}
	.a3s-sheet__head {{ position: absolute; top: 0; left: 0; width: 210mm; }}
	.a3s-sheet__foot {{ position: absolute; bottom: 0; left: 0; width: 210mm; }}
	.a3s-letter {{ position: relative; z-index: 1; /* over a footer that runs up the page, as a watermark */
		padding: {margins or ((str(letterhead_margins(company, head)[0]) if header else "25") + "mm 20mm 0 17.5mm")};
		font-family: "Book Antiqua", "Palatino Linotype", Palatino, serif; font-size: 12pt; line-height: 1.45; color: #000; }}
	.a3s-letter p {{ margin: 0 0 6pt; }}
	.a3s-letter table {{ border-collapse: collapse; }}
	{"" if signed else ".a3s-sign { visibility: hidden; }"}
	</style></head><body>{sheets}</body></html>"""
	return get_pdf(html)


class CapturedDocument(Exception):
	"""Raised with a paper's generated HTML when the editor asks for it (edited_body)."""

	def __init__(self, html):
		super().__init__("captured")
		self.html = html


#: A paper and its edited copy share one key where two codes print the same paper: the Bank
#: Quotation is the project proposal (api/loan_print.proposal).
EDIT_KEYS = {"BANK-QUOTATION": "BANK-PROJECT-PROPOSAL"}


def edit_key(code):
	return EDIT_KEYS.get(code, code)


def edited_body(installation, code, html):
	"""The HTML a job's paper prints: as someone edited it on the portal (Edited Document), else
	as generated - the one place every task's printed paper passes before it becomes a PDF.

	The editor (api/document_editor) reads the generated HTML here too: it asks for one paper
	(frappe.flags.a3s_capture_document) and gets it raised back before any PDF is made."""
	key = edit_key(code)
	if frappe.flags.get("a3s_capture_document") == key:
		raise CapturedDocument(html)
	name = installation if isinstance(installation, str) else getattr(installation, "name", None)
	if not name:
		return html
	saved = frappe.db.get_value("Edited Document", {"solar_installation": name, "document_code": key}, "html")
	return saved or html


def plain_pdf(html, margins="12mm"):
	"""`html` as A4 pages that flow - a long list runs on, its table head repeated - in
	`margins` (CSS), scaled as letterhead_pdf scales for the server's wkhtmltopdf."""
	from frappe.utils.pdf import get_pdf

	zoom = 1 if _patched_wkhtmltopdf() else 1.3046
	page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
	.print-format {{ margin-top: {margins}; margin-bottom: {margins}; margin-left: {margins}; margin-right: {margins}; }}
	body {{ margin: 0; zoom: {zoom}; font-family: "Book Antiqua", "Palatino Linotype", Palatino, serif; font-size: 10pt; color: #000; }}
	table {{ border-collapse: collapse; width: 100%; }}
	thead {{ display: table-header-group; }}
	tr {{ page-break-inside: avoid; }}
	a {{ color: #0b57d0; }}
	</style></head><body>{html}</body></html>"""
	return get_pdf(page)


def maps_link(lat, lng):
	"""Google Maps pin for a point (no start location needed, so it works in PDF in-app browsers), or "" without one."""
	from frappe.utils import flt

	if not (flt(lat) or flt(lng)):
		return ""
	return f"https://www.google.com/maps/search/?api=1&query={flt(lat, 6)},{flt(lng, 6)}"


def _patched_wkhtmltopdf():
	"""Whether the server's wkhtmltopdf is the patched-Qt build, which lays out at true size."""
	import subprocess

	if not hasattr(_patched_wkhtmltopdf, "result"):
		try:
			out = subprocess.run(["wkhtmltopdf", "-V"], capture_output=True, text=True, timeout=10).stdout
		except Exception:
			out = ""
		_patched_wkhtmltopdf.result = "patched qt" in out.lower()
	return _patched_wkhtmltopdf.result


def bank_proposal(inst, survey, section):
	"""What the bank's project proposal prints about the system, worked out once."""
	from a3_sola.api.portal_fields import link_title
	from a3_sola.api.print_cover import TILT_ORIENTATION

	kw = flt(inst.capacity_kw)
	# The panel and inverter the job is built with - not the alternates kept beside them for
	# choice (`is_option`), which would print another make and add their counts in.
	panels = [r for r in inst.get("panels") or [] if not r.get("is_option")] or (inst.get("panels") or [])[:1]
	inverters = [r for r in inst.get("inverters") or [] if not r.get("is_option")] or (inst.get("inverters") or [])[:1]
	panel = (panels or [None])[0]
	inverter = (inverters or [None])[0]
	bos = {r.item: r for r in inst.get("bos_items") or []}
	mounting = (inst.get("mounting_expenses") or [None])[0]
	roof = link_title("Roof Type", inst.roof_type) if inst.get("roof_type") else ""
	district = (section.district if section else "") or (frappe.db.get_value("Lead", inst.lead, "city") if inst.get("lead") else "")
	phase = inst.get("connection_type") or ""

	def make(row, field):
		return link_title("Component Make", row.get(field)) if row and row.get(field) else ""

	def bos_row(name, spec, makes):
		r = bos.get(name)
		return {"spec": (r.specification if r and r.specification else spec), "make": (make(r, "make") if r else "") or makes,
			"nos": (("%g" % flt(r.numbers)) if r and flt(r.numbers) else "Ls.")}

	from a3_sola.api.microinverter import uses_microinverter

	micro = uses_microinverter(inst)  # no DCDB with a micro inverter
	from a3_sola.api.print_cover import roof_area

	area = roof_area(kw)
	return frappe._dict({
		"kw": "%g" % kw, "phase": phase,
		"site": "Residential Building in {0}".format(district.upper()) if district else "Residential Building",
		"tilt": TILT_ORIENTATION,
		"plant": "Grid Connected" if (inst.get("system_type") or "On-Grid") == "On-Grid" else inst.system_type,
		"roof_area": "%d Sq. Ft." % round(area), "roof": roof,
		"generation": "%g - %g units" % (round(kw * 3), round(kw * 4)),
		"components": [
			{"item": "Solar Panels", "spec": "{0:g} Wp {1}".format(flt(panel.panel_capacity_wp), panel.panel_type or "") if panel else "",
			 "make": make(panel, "panel_make"), "nos": "%g" % sum(flt(r.nos) for r in panels) if panel else ""},
			{"item": "Solar PV Inverter", "spec": "{0:g}kW {1} On-Grid {2}Inverter and Online Monitoring".format(
				flt(inverter.inverter_capacity_kw), inverter.inverter_phase or phase, "Micro " if micro else "") if inverter else "",
			 "make": make(inverter, "inverter_make"), "nos": "%g" % sum(flt(r.nos) for r in inverters) if inverter else ""},
			{"item": "DCDB", **({"spec": "Not required for micro inverter", "make": "", "nos": "0"} if micro else
				bos_row("DCDB", "With PV Fuses at input, DC Isolator and Type 2 DC SPD in IP65 rated enclosure", "ABB/Eaton, Mersen"))},
			{"item": "ACDB", **bos_row("ACDB", "With MCB and Type 2 AC SPD in PC/ABS/CRCA IP54 rated enclosure", "ABB/Eaton, Mersen/Citel")},
			{"item": "DC Cables", **bos_row("DC Cable", "UV Rated Solar Copper Cable with E-Beam Cross Linked sheath and insulation", "Apar/ Seichem")},
			{"item": "AC Cables", **bos_row("AC Cable", "Type: PVC/XLPE Aluminium", "Apar/ Polycab")},
			{"item": "Earthing", **bos_row("Earthing", "Maintenance Free Chemical Earthing with 250 microns Copper Bonded Earth Rod of 14 mm dia / 1.2 m long", "Excel Earthing")},
			{"item": "Lightning Protection", **bos_row("Lightning Protection", "Single Spike Air Termination Rod with insulated base and chemical earth kit", "Excel Earthing")},
			{"item": "Solar Energy Meter", **bos_row("Solar Energy Meter", "Type: Watt-hour Meter", "L&T")},
			{"item": "Solar PV Roof Mounting Structure", "spec": (mounting.specification if mounting and mounting.specification else "Epoxy Coated GP Tubes"),
			 "make": make(mounting, "make") or "Apollo/ Equivalent", "nos": "%g kWp" % kw},
			{"item": "Installation, Testing, Commissioning", "spec": "Complying with Electrical Inspectorate & KSEB standards", "make": "", "nos": ""},
		],
	})


def _party_address(address, inst):
	"""Where the consumer lives, as a party to a document names it - house, street, place,
	without state and PIN - from the address record, else the lead's town."""
	if address:
		return ", ".join(p for p in (address.address_line1, address.address_line2, address.city) if p)
	lead = inst.get("lead")
	return (frappe.db.get_value("Lead", lead, "city") or "") if lead else ""


def _address_text(address):
	if not address:
		return ""
	parts = [
		address.address_line1,
		address.address_line2,
		address.city,
		address.state,
		address.pincode,
	]
	return ", ".join(str(p) for p in parts if p)


def serial_rows(installation):
	return [
		{
			"component_type": row.component_type,
			"serial_no": row.serial_no,
			"manufacturer": row.manufacturer,
			"model_number": row.model_number,
			"wattage": row.wattage,
			"dcr_certificate_no": row.dcr_certificate_no,
		}
		for row in installation.serials
	]


def ehs_rows(survey):
	"""The EHS checklist as the survey answered it - every question, blank where there is no
	survey - each with its wording on the bank's page (`requirement`, `guidance`, `review`)."""
	from a3_sola.setup.ehs_checklist import EHS_PRINT, EHS_QUESTIONS

	answers = {row.question_code: row for row in (survey.ehs_checklist if survey else [])}
	rows = []
	for q in EHS_QUESTIONS:
		row = answers.get(q["code"]) or frappe._dict()
		requirement, guidance, review = EHS_PRINT.get(q["code"], (q["text"], "", ""))
		rows.append({
			"code": q["code"],
			"phase": row.get("phase") or q["phase"],
			"question": row.get("question_text") or q["text"],
			"response": row.get("response"),
			"remarks": row.get("remarks"),
			"requirement": requirement, "guidance": guidance, "review": review,
		})
	return rows


# ------------------------------------------------------------------- generation
@frappe.whitelist()
def generate_document(installation, template_code, force=False, source_doctype=None, source_name=None):
	"""Render one template, attach it and register it. Idempotent - regenerating replaces.

	With a source, the PDF is attached to that task document and the register row on the
	installation names it; without one, it is attached to the installation as before.
	"""
	inst = frappe.get_doc("Solar Installation", installation)
	inst.check_permission("write")
	source = (source_doctype, source_name) if source_doctype and source_name else None

	template = frappe.db.get_value(
		"Solar Document Template",
		{"template_code": template_code, "company": inst.company},
		"name",
	) or frappe.db.get_value("Solar Document Template", {"template_code": template_code}, "name")
	if not template:
		frappe.throw(_("Document template {0} does not exist.").format(template_code))

	tpl = frappe.get_cached_doc("Solar Document Template", template)
	if not tpl.is_active:
		frappe.throw(_("Document template {0} is not active.").format(tpl.document_name))

	context = get_document_context(inst, tpl, source=source)
	try:
		html = frappe.render_template(tpl.body_template or "", context)
	except Exception as exc:
		frappe.throw(
			_("Template {0} failed to render: {1}").format(tpl.document_name, exc),
			title=_("Template Error"),
		)

	target_doctype, target_name = source or ("Solar Installation", inst.name)
	# Forms 1, 2 and 3 are the team's own KSEBL forms, with their printed labels
	# (api/form1_print, api/form2_print, api/form3_print), and the KSEB Solar Agreement its
	# own Word layout (api/kseb_agreement_print).
	content = None
	if tpl.template_code == "KSEB-FORM-1":
		from a3_sola.api import form1_print

		content = form1_print.render(inst)[1]
	elif tpl.template_code == "KSEB-FORM-2":
		from a3_sola.api import form2_print

		pack = frappe.get_doc(*source) if source and source[0] == "Document Pack" else None
		content = form2_print.render(inst, pack=pack)[1]
	elif tpl.template_code == "KSEB-FORM-3":
		from a3_sola.api import form3_print

		content = form3_print.render(inst)[1]
	elif tpl.template_code == "KSEB-NETMETER-AGREEMENT":
		from a3_sola.api import kseb_agreement_print

		content = kseb_agreement_print.render(inst)[1]
	elif tpl.template_code == "KSEB-TESTING-CHECKLIST":
		# The team's CHECKLIST.xlsx layout, from the job and its commissioning report.
		from a3_sola.api import kseb_checklist_print

		content = kseb_checklist_print.render(inst)[1]
	elif tpl.template_code == "KSEB-COVERING-COMPLETION":
		# The Word file "To The Asst. Engineer-Covering Letter" (api/kseb_covering_print).
		from a3_sola.api import kseb_covering_print

		content = kseb_covering_print.render(inst)[1]
	elif tpl.template_code == "PAYMENT-STATEMENT":
		# What was received and what is payable, signed and sealed (api/payment_statement_print).
		from a3_sola.api import payment_statement_print

		content = payment_statement_print.render(inst)[1]
	elif tpl.template_code == "NET-METERING-AGREEMENT":
		# The PM Surya Ghar portal's Net Metering Agreement (api/net_metering_print).
		from a3_sola.api import net_metering_print

		content = net_metering_print.render(inst)[1]
	elif tpl.template_code == "MNRE-CONSUMER-VENDOR-AGREEMENT":
		# The consumer-vendor agreement, word for word as the team's Word file (api/vendor_agreement_print).
		from a3_sola.api import vendor_agreement_print

		content = vendor_agreement_print.render(inst)[1]
	elif tpl.template_code == "KSEB-NETMETER-REQUEST":
		# The Word file "To The Asst. Engineer-Net Meter" (api/kseb_netmeter_print).
		from a3_sola.api import kseb_netmeter_print

		content = kseb_netmeter_print.render(inst)[1]
	cover = bank_proposal_cover(inst, context) if tpl.template_code == "BANK-PROJECT-PROPOSAL" else None
	file_url = _attach(target_doctype, target_name, tpl, html, content=content, customer=job_customer(inst), cover=cover)
	_log_generation(inst, tpl, file_url, target_doctype, target_name)
	# The task that generated the document is the truth about which task it belongs to;
	# the template's own stage code is only the answer when nothing generated it.
	task_code = _task_code_of(context.get("task")) or tpl.stage_code
	register_document(
		inst, task_code, target_doctype, target_name, tpl.document_name, file_url,
		kind="Generated", template=tpl.name, save=False,
	)

	inst.flags.ignore_validate_update_after_submit = True
	inst.save(ignore_permissions=True)
	return {
		"template": tpl.document_name,
		"template_code": tpl.template_code,
		"template_name": tpl.name,
		"template_version": tpl.version,
		"file_url": file_url,
	}


def _task_code_of(doc):
	if doc is None:
		return None
	from a3_sola.api.tasks import code_for

	return code_for(doc)


def _attach(target_doctype, target_name, template, html, content=None, customer=None, cover=None):
	"""The PDF, attached to the task document that produced it (or the installation) - made
	from `html`, unless the PDF itself (`content`) is given - named for its `customer` first.

	Regenerating replaces: the previous file of the same name on the same document goes.
	"""
	from frappe.utils.pdf import get_pdf

	file_name = customer_file_name(customer, template.document_name or template.template_code)
	for existing in frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": target_doctype,
			"attached_to_name": target_name,
			"file_name": file_name,
		},
		pluck="name",
	):
		frappe.delete_doc("File", existing, ignore_permissions=True, force=True)

	# The bank's loan pair goes on the company letterhead, as the Word originals do.
	if content is not None:
		pass
	elif template.get("template_code") in LETTERHEAD_TEMPLATES:
		content = letterhead_pages_pdf(html, template.get("company"), letter_head=rim_letter_head(template.get("company")))
	elif template.get("template_code") in ONE_PAGE_TEMPLATES:
		content = one_page_flow_pdf(html, template.get("company"), letter_head=rim_letter_head(template.get("company")))
	elif template.get("template_code") in LETTERHEAD_FLOW_TEMPLATES:
		content = letterhead_flow_pdf(html, template.get("company"), letter_head=rim_letter_head(template.get("company")), cover=cover)
	else:
		content = get_pdf(f"<div style='font-family:serif;font-size:12px'>{html}</div>")
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": target_doctype,
			"attached_to_name": target_name,
			"is_private": 1,
			"content": content,
		}
	).insert(ignore_permissions=True)
	return file_doc.file_url


def _log_generation(installation, template, file_url, source_doctype=None, source_name=None):
	values = {
		"template_version": template.version,
		"generated_on": now_datetime(),
		"generated_by": frappe.session.user,
		"file": file_url,
		"is_stale": 0,
		"source_doctype": source_doctype,
		"source_document": source_name,
	}
	for row in installation.generated_documents:
		if row.solar_document_template == template.name:
			row.update(values)
			return
	installation.append(
		"generated_documents",
		{
			"solar_document_template": template.name,
			"document_name": template.document_name,
			"status": "Generated",
			**values,
		},
	)


# ------------------------------------------------------------------- the register
#: Attach fields on task documents whose files belong in the installation's register.
#: (fieldname, register document name). Driven from `tasks.sync_from_document`.
REGISTERED_ATTACHMENTS = {
	"Commissioning Report": [
		("commissioning_certificate", "Commissioning certificate"),
		("net_meter_photograph", "Net meter photograph"),
	],
	"Portal Application": [("approval_attachment", "Approval letter")],
	"Statutory Fee Payment": [("receipt", "Payment receipt")],
	"Solar Agreement": [
		("stamp_paper_scan", "Stamp paper scan"),
		("signed_agreement", "Signed agreement"),
		("solar_meter_calibration_certificate", "Meter calibration certificate"),
	],
	"Subsidy Claim": [
		("pcr_acknowledgement", "Portal acknowledgement"),
		("disbursement_proof", "Subsidy credit confirmation"),
		("customer_bank_confirmation", "Customer bank confirmation"),
	],
	"Installation Work Order": [("height_work_permit", "Height work permit")],
	"Installation Task": [
		("certificate", "Completion certificate"),
		("dcr_certificate", "DCR certificate"),
		("signed_checklist", "Signed testing checklist"),
		("meter_test_certificate", "Meter test certificate"),
		("sld_attachment", "Approved single line diagram"),
		("structure_drawing_attachment", "Structure drawing"),
		("bank_advice", "Bank advice"),
	],
	"Customer Review": [("google_review_screenshot", "Google review screenshot")],
}


def register_document(installation, task_code, source_doctype, source_name, document_name, file_url,
                      kind="Uploaded", template=None, reference_no=None, document_date=None, save=True):
	"""Record a file in the installation's document register, naming where it came from.

	The one write path. An Expected row for the task is filled when there is one for this
	document; otherwise a row is appended. Registering the same (source, document) twice
	updates the row rather than adding another, so callers can be careless about repeats.
	"""
	inst = (
		frappe.get_doc("Solar Installation", installation)
		if isinstance(installation, str)
		else installation
	)
	row = _match_register_row(inst, task_code, template, document_name, source_doctype, source_name)
	if row is None:
		row = inst.append(
			"documents",
			{"stage_code": task_code, "document_name": document_name, "is_mandatory": 0},
		)
	row.document_kind = kind
	row.attachment = file_url
	row.source_doctype = source_doctype
	row.source_document = source_name
	if template:
		row.solar_document_template = template
	if reference_no:
		row.document_reference_no = reference_no
	row.document_date = document_date or row.document_date or frappe.utils.today()
	if save:
		inst.flags.ignore_validate_update_after_submit = True
		# Filing a paper never fails on a field the job lacks (an old job's lead), as stages._save.
		inst.flags.ignore_mandatory = True
		inst.save(ignore_permissions=True)
	return row


def _match_register_row(inst, task_code, template, document_name, source_doctype, source_name):
	# the same file registered again by the same document
	for row in inst.documents:
		if row.source_doctype == source_doctype and row.source_document == source_name and (
			(template and row.solar_document_template == template) or row.document_name == document_name
		):
			return row
	# an expectation waiting to be met
	for row in inst.documents:
		if row.attachment or (task_code and row.stage_code and row.stage_code != task_code):
			continue
		if (template and row.solar_document_template == template) or row.document_name == document_name:
			return row
	return None


def unregister_document(installation, source_doctype, source_name, save=True):
	"""A cancelled document takes its files out of the register.

	A row the task template expected goes back to Expected; a row the document added goes.
	"""
	inst = (
		frappe.get_doc("Solar Installation", installation)
		if isinstance(installation, str)
		else installation
	)
	changed = False
	for row in list(inst.documents):
		if not (row.source_doctype == source_doctype and row.source_document == source_name):
			continue
		changed = True
		if row.solar_document_template or row.is_mandatory:
			row.document_kind = "Expected"
			row.attachment = None
			row.source_doctype = None
			row.source_document = None
			row.document_date = None
			row.is_verified = 0
		else:
			inst.remove(row)
	if changed and save:
		inst.flags.ignore_validate_update_after_submit = True
		inst.save(ignore_permissions=True)
	return changed


def register_attachments(installation, doc, task_code, save=True):
	"""Every file a task document holds, into the register: its declared Attach fields, its
	`uploads` rows and its `generated` rows - whichever of those the doctype has."""
	changed = False
	for fieldname, document_name in REGISTERED_ATTACHMENTS.get(doc.doctype, ()):
		file_url = doc.get(fieldname)
		if not file_url:
			continue
		register_document(
			installation, task_code, doc.doctype, doc.name, document_name, file_url,
			kind="Uploaded", save=False,
		)
		changed = True
	for row in doc.get("uploads") or []:
		if not row.get("attachment"):
			continue
		register_document(
			installation, task_code, doc.doctype, doc.name, row.document_name, row.attachment,
			kind="Uploaded", reference_no=row.get("reference_no"), document_date=row.get("document_date"),
			save=False,
		)
		changed = True
	for row in doc.get("generated") or []:
		if not row.get("file"):
			continue
		register_document(
			installation, task_code, doc.doctype, doc.name, row.document_name, row.file,
			kind="Generated", template=row.get("solar_document_template"), save=False,
		)
		changed = True
	if changed and save:
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
	return changed


def register_print(doc, installation, document_name, task_code, print_format=None, save=True):
	"""Print a document to PDF, attach it to itself and register it on the installation.

	For the ERPNext documents that carry a task - order, purchase order, delivery note -
	whose "generated document" is their own print.
	"""
	pdf = frappe.get_print(doc.doctype, doc.name, print_format, as_pdf=True)
	file_name = customer_file_name(job_customer(installation), f"{document_name} {doc.name}")
	for existing in frappe.get_all(
		"File",
		filters={"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "file_name": file_name},
		pluck="name",
	):
		frappe.delete_doc("File", existing, ignore_permissions=True, force=True)
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
			"is_private": 1,
			"content": pdf,
		}
	).insert(ignore_permissions=True)
	return register_document(
		installation, task_code, doc.doctype, doc.name, document_name, file_doc.file_url,
		kind="Generated", save=save,
	)


#: ERPNext documents that register their own print on submit.
ERPNEXT_PRINTS = {
	"Purchase Order": ("PROC", "Purchase order"),
	"Purchase Receipt": ("PROC", "Purchase receipt"),
	"Delivery Note": ("DISP", "Delivery note"),
}


def register_erpnext_document(doc, method=None):
	"""doc_event: an ERPNext document with a `solar_installation` files its print."""
	spec = ERPNEXT_PRINTS.get(doc.doctype)
	installation = doc.get("solar_installation")
	if not spec or not installation:
		return
	try:
		register_print(doc, installation, spec[1], spec[0])
	except Exception:
		frappe.log_error(frappe.get_traceback(), f"a3_sola: register print {doc.doctype} {doc.name}")


@frappe.whitelist()
def generate_document_pack(installation, stage_code=None):
	"""Generate every due, applicable, active template.

	Failures are reported per document - one bad template must not abort the pack.
	"""
	inst = frappe.get_doc("Solar Installation", installation)
	inst.check_permission("write")

	set_name = resolve_template_set(inst)
	if not set_name:
		frappe.throw(_("No document template set matches this installation."))

	template_set = frappe.get_cached_doc("Document Template Set", set_name)
	results = []
	for row in sorted(template_set.templates, key=lambda r: (r.display_order or 0, r.idx)):
		tpl = frappe.get_cached_doc("Solar Document Template", row.solar_document_template)
		if not tpl.is_active:
			continue
		if stage_code and tpl.stage_code != stage_code:
			continue
		try:
			outcome = generate_document(inst.name, tpl.template_code)
			results.append({"template": tpl.document_name, "status": "generated", **outcome})
		except Exception as exc:
			frappe.db.rollback()
			results.append({"template": tpl.document_name, "status": "failed", "error": str(exc)})
	return results


# ------------------------------------------------------------------------ stale
#: Source fields whose change invalidates a generated document.
WATCHED_FIELDS = {
	"Solar Consumer": (
		"consumer_name", "consumer_number", "tariff_category", "connection_type",
		"connected_load_watts", "bank_account_no", "bank_ifsc_code", "bank_account_holder_name",
		"installation_address", "local_body_name", "village", "survey_number",
	),
	"Solar Installation": (
		"capacity_kw", "national_portal_application_id", "jan_samarth_id", "loan_sanction_no",
		"spin", "discom_section", "module_make", "module_count", "inverter_make",
	),
	"Company": (
		"registered_vendor_name", "mnre_vendor_registration_no", "epc_name",
		"payee_bank_account_no", "payee_bank_ifsc",
	),
}


def mark_stale_on_change(doc, method=None):
	"""Flag generated documents whose context has changed.

	An edited consumer number must visibly invalidate the letters that carried it - a
	document already issued has left the building.
	"""
	watched = WATCHED_FIELDS.get(doc.doctype)
	if not watched or doc.is_new():
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	if not any(before.get(f) != doc.get(f) for f in watched):
		return

	installations = _installations_for(doc)
	for name in installations:
		count = frappe.db.sql(
			"""update `tabGenerated Document Log`
			   set is_stale = 1
			   where parent = %s and parenttype = 'Solar Installation' and is_stale = 0""",
			(name,),
		)
		frappe.db.set_value(
			"Solar Installation",
			name,
			"stale_document_count",
			frappe.db.count("Generated Document Log", {"parent": name, "is_stale": 1}),
			update_modified=False,
		)


def _installations_for(doc):
	if doc.doctype == "Solar Installation":
		return [doc.name]
	if doc.doctype == "Solar Consumer":
		return frappe.get_all("Solar Installation", filters={"solar_consumer": doc.name}, pluck="name")
	if doc.doctype == "Company":
		return frappe.get_all(
			"Solar Installation", filters={"company": doc.name, "docstatus": ["<", 2]}, pluck="name"
		)
	return []


def sanction_number(loan, inst=None):
	"""The loan's sanction number as the bank's papers print it: the bank's own (Loan Sanction No),
	else the job's, else the Jan Samarth digital sanction's - "Digital Sanction for your
	application : ANS-SOLAR-…" on the approval letter, the sanction the loan has until the bank's."""
	if not loan:
		return ""
	return (loan.get("loan_sanction_no") or (inst.get("loan_sanction_no") if inst else None)
		or loan.get("jan_samarth_id") or (inst.get("jan_samarth_id") if inst else None) or "")


def _printed_loan(loan, inst):
	"""A copy of the loan to print from, its sanction number filled (sanction_number) - never the
	record itself, which may be saved after the print."""
	if not loan:
		return loan
	copy = frappe._dict(loan.as_dict())
	copy.loan_sanction_no = sanction_number(loan, inst)
	return copy
