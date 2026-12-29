# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Quotation Format: a company's admin words and lays out its own quotation -
the short (3-page) layout and the full proposal document - and previews it before saving.

Kept on the Company (FIELD, JSON), only where it differs from the built-in, so a company that
saves nothing prints as before. The print helpers read it through own() / settings().

Text reaches wkhtmltopdf unescaped, so no text may hold < or > (_text): that keeps tags, and
with them file:// or remote fetches, out of every print."""

import json
import re
from html import unescape

import frappe
from frappe import _
from frappe.utils import cint

from a3_sola.api.portal_users import _company, require_admin

ROUTE = "/a3solaportal/quotation-format"
FIELD = "a3s_quotation_format"
LINE_LIMIT, TEXT_LIMIT = 500, 6000
#: The print formats of each layout, per document.
LAYOUTS = {
	"short": {"Quotation": "Prime Quotation", "Solar Proposal": "Prime Proposal"},
	"long": {"Quotation": "Solar Quotation", "Solar Proposal": "Solar Proposal Document"},
}
BANK_FIELDS = (("payee_legal_name", "Account name"), ("payee_bank_name", "Bank"), ("payee_bank_account_no", "Account number"),
	("payee_bank_branch", "Branch"), ("payee_bank_ifsc", "IFSC code"))
#: A new page in the company's own About Us text.
PAGE_BREAK = "---"
ABOUT_PAGE_LINES, ABOUT_LINE_CHARS = 34, 75
#: The company's own headed sections.
SECTION_LIMIT = 8

#: (section title, layouts it applies to, the key that switches it off - None where it always
#: prints, [(key, type, label, built-in, extra[, layouts of this field alone])]), in print order.
#: types: text, lines (a textarea), int (extra = (min, max)), bool, colour, choice (extra = options).
#: A built-in of None depends on the company (defaults()).
SCHEMA = (
	("Heading and reference", "short", None, [
		("heading", "text", "Heading", "QUOTATION", None),
		("subject", "text", "Subject line", "Quotation for Supply of {capacity} {phase} {system} system{with_panels}.",
			("capacity", "phase", "system", "panels", "with_panels")),
		("ref_prefix", "text", "Reference prefix", None, "As in PE/201226/01"),
		("subsidy_note", "text", "Subsidy note", "Subsidy of Rs {amount} will be credited to the customer's bank account.", ("amount",)),
	]),
	("Cover page", "long", "show_cover", [
		("cover_title", "text", "Cover title (empty = Solar Project Quotation / Proposal)", "", None),
	]),
	("Covering letter", "long", "show_letter", [
		("letter_opening", "lines", "Letter opening, one paragraph per row", None, None),
		("letter_closing", "lines", "Letter closing, one paragraph per row", None, None),
	]),
	("About Us", "long", "show_about", [
		("about_us", "lines", "About Us pages. '# ' starts a heading, '- ' a bullet, a line of --- a new page", None, None),
	]),
	("Executive summary", "long", "show_summary", [
		("summary_title", "text", "Heading", "Proposed Clean Energy Solution", None),
	]),
	("Component specifications", "long", "show_specs", [
		("specs_title", "text", "Heading", "Specifications & Quantity of Major Components", None),
	]),
	("Price and charges", "both", None, [
		("cost_title", "text", "Heading", "Solar Power Plant Cost", None, "long"),
	]),
	("Product table", "short", "show_products", []),
	("Validity", "short", None, [
		("validity_days", "int", "Valid for (days, 0 hides the line)", 15, (0, 365)),
		("validity_text", "text", "Validity wording", "This offer is valid till {date}.", ("date",)),
	]),
	("Commercial terms", "both", "show_terms", [
		("terms_heading", "text", "Heading", "Commercial Terms and Conditions: -", None, "short"),
		("terms_title", "text", "Heading", "General Terms & Conditions", None, "long"),
		("terms", "lines", "Terms (tick Sub-point to indent one under the point above)", None, None),
		("show_kseb", "bool", "Show the KSEB charges", 1, None, "short"),
		("kseb_heading", "text", "KSEB charges heading", "KSEB Charges will be Included.", None, "short"),
	]),
	("Payment terms", "both", "show_payment", [
		("payment_heading", "text", "Heading", "Payment and Terms: -", None, "short"),
		("payment_title", "text", "Heading", "Payment Terms:", None, "long"),
		("payment_stages", "lines", "Payment stages", None, None),
		("show_bank", "bool", "Show the bank details", 1, None),
		("show_qr", "bool", "Show the payment QR code", 1, None),
	]),
	("Delivery schedule", "both", "show_schedule", [
		("schedule_title", "text", "Heading", "Schedule of Delivery, Installation and Commissioning", None, "long"),
		("schedule", "lines", "Delivery schedule", None, None),
	]),
	("Warranty", "both", "show_warranty", [
		("warranty_heading", "text", "Heading", "Warranty: -", None, "short"),
		("warranty_title", "text", "Heading", "Warranty: -", None, "long"),
		("warranty_note", "text", "Opening sentence",
			"Warranty is provided directly by the manufacturer as per terms and conditions mentioned in the User Manual / Warranty card.", None, "short"),
		("inverter_years", "int", "Inverter warranty years (0 = as each make records)", 0, (0, 50)),
		("module_years", "int", "Panel product warranty years (0 = as the make records)", 0, (0, 50)),
		("module_wording", "choice", "Panel warranty wording", "",
			(("", "As the layout has it"), ("split", "Product and performance years"), ("output", "Output guarantee"), ("plain", "Years only"))),
		("extra_warranty", "lines", "More warranty points", "", None),
	]),
	("Scope of work", "long", "show_scope", [
		("scope_title", "text", "Heading", "Scope of Work", None),
		("scope_company", "lines", "Your scope, each as 'Category: text'", None, None),
		("scope_customer", "lines", "Customer's scope, each as 'Category: text'", None, None),
	]),
	("Your own sections", "both", None, [("sections", "sections", "Sections of your own", [], None)]),
	("Way forward", "long", "show_way_forward", [
		("way_title", "text", "Heading", "Way Forward", None),
		("way_forward", "lines", "Way forward, one paragraph per row", None, None),
		("contacts", "lines", "Contacts, each as 'Name | Designation | Phone' (up to 3)", None, None),
	]),
	("Look", "short", None, [
		("highlight", "colour", "Highlight colour", "#ffff00", None),
		("accent", "colour", "Accent colour", "#e3120b", None),
		("gap", "int", "Gap between blocks (px)", 24, (8, 60)),
	]),
)
FIELDS = {f[0]: f[:5] for _t, _l, _s, fields in SCHEMA for f in fields}
FIELDS.update({show: (show, "bool", title, 1, None) for title, _l, show, _f in SCHEMA if show})
#: The full document's section headings a company may reword: {key: built-in}.
TITLES = {key[:-6]: f[3] for key, f in FIELDS.items() if key.endswith("_title") and key != "cover_title"}

#: What a company other than the site's own starts with: the built-in wording elsewhere is
#: the site company's (company_defaults.home_company), and no other company's to print.
NEUTRAL_ABOUT = """# About {company}
{company} designs, supplies, installs and commissions solar power systems for homes, businesses and institutions.
- Site survey and system design
- Supply of panels, inverters and balance of system
- Installation, testing and commissioning
- Support with approvals and after-sales service"""
NEUTRAL_TERMS = ("Prices are as quoted above; taxes apply as applicable.",
	"Any work not listed in this offer is charged separately.",
	"The customer provides safe access to the site, with water and electricity during the work.",
	"Statutory approvals follow the rules of the electricity utility.",
	"Any subsidy is subject to the scheme's rules.")
NEUTRAL_SCHEDULE = ("Material delivery: within 2 to 3 weeks of the advance payment.",
	"Installation: within 1 week of material delivery.",
	"Commissioning: after the utility's inspection and approval.")
NEUTRAL_SCOPE = (("Company", "Design", "System design and engineering"),
	("Company", "Supply", "Supply of the components listed in this offer"),
	("Company", "Installation", "Installation, testing and commissioning"),
	("Customer", "Site", "Shadow-free space and safe access for the installation"),
	("Customer", "Documents", "The documents needed for approvals"))


def is_home(company):
	"""Whether `company` prints the site's own built-ins (no company: as ever)."""
	from a3_sola.api.company_defaults import home_company

	return not company or company == home_company()


def site_text(company, fieldname):
	"""The HTML of A3 Sola Settings' `fieldname` - the terms or the delivery schedule - for the
	site's own company; neutral points for any other."""
	if not is_home(company):
		return lines_to_html("\n".join(NEUTRAL_TERMS if fieldname == "terms_and_conditions_text" else NEUTRAL_SCHEDULE))
	from a3_sola.api.settings import get_settings

	return get_settings().get(fieldname) or ""


def site_scope(company):
	"""[(responsibility, category, text)] of the scope of work a company starts with."""
	if not is_home(company):
		return list(NEUTRAL_SCOPE)
	from a3_sola.api.settings import get_settings

	return [(r.responsibility, r.category, r.scope_text) for r in
		sorted(get_settings().get("scope_of_work") or [], key=lambda r: (cint(r.display_order), r.idx))]


def about_us(company, mine):
	"""The About Us text `company` prints; None for the built-in designed pages."""
	if mine.get("about_us"):
		return mine["about_us"]
	if is_home(company):
		return None
	return NEUTRAL_ABOUT.format(company=frappe.db.get_value("Company", company, "company_name") or company)


def titles(company):
	mine = own(company) if company else {}
	return {key: mine.get(key + "_title") or builtin for key, builtin in TITLES.items()}


def lines(text):
	return [line.strip() for line in (text or "").splitlines() if line.strip()]


def html_to_lines(html):
	"""The points of a terms HTML as the textarea has them: a sub-point indented two spaces."""
	html = re.sub(r'<(li|p)[^>]*ql-indent-\d[^>]*>', "\n  ", html or "")
	html = re.sub(r"<(li|p)[^>]*>|<br\s*/?>", "\n", html)
	text = unescape(re.sub(r"<[^>]+>", "", html)).replace("\xa0", " ").replace("<", "").replace(">", "")
	return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def lines_to_html(text):
	"""Terms as printed: a bulleted list, indented lines as a list inside their point."""
	out, sub = [], False
	for line in (text or "").splitlines():
		if not line.strip():
			continue
		indented = line.startswith(("  ", "\t"))
		point = line.strip()
		if point.endswith(":"):
			point = "<strong>{0}</strong>".format(point)
		if indented and out:
			if not sub:
				out[-1] = out[-1][:-len("</li>")] + "<ul>"
		elif sub:
			out.append("</ul></li>")
		sub = indented and bool(out)
		out.append("<li>{0}</li>".format(point))
	if sub:
		out.append("</ul></li>")
	return "<ul>{0}</ul>".format("".join(out)) if out else ""


def about_pages(text):
	"""[[(kind, text), ...], ...] - the company's About Us, page by page; headings numbered."""
	pages, number = [[]], 0
	for line in lines(text):
		if line == PAGE_BREAK:
			if pages[-1]:
				pages.append([])
		elif line.startswith("# "):
			number += 1
			pages[-1].append(("h2", "{0}.\u00a0 {1}".format(number, line[2:])))
		elif line.startswith("- "):
			pages[-1].append(("li", line[2:]))
		else:
			pages[-1].append(("p", line))
	return [p for p in pages if p]


def own(company):
	"""What `company` has changed; {} for none. During a preview, the unsaved form."""
	draft = frappe.flags.get("a3s_quotation_draft")
	if draft and draft["company"] == company:
		return draft["own"]
	raw = frappe.db.get_value("Company", company, FIELD) if company else None
	try:
		data = json.loads(raw) if raw else {}
	except ValueError:
		data = {}
	return data if isinstance(data, dict) else {}


def settings(company):
	"""Every setting: the company's own, else the built-in (None where it depends on records)."""
	out = {key: f[3] for key, f in FIELDS.items()}
	out.update(own(company))
	return out


def quotation_format_settings(doc):
	"""Jinja: settings() for the short layout, with the company's abbreviation as its REF prefix."""
	out = frappe._dict(settings(doc.get("company")))
	out.ref_prefix = out.ref_prefix or frappe.db.get_value("Company", doc.get("company"), "abbr") or "QT"
	return out


def defaults(company):
	"""The built-in of every setting for `company`, as the page shows it."""
	from a3_sola.api import print_cover as pc

	doc = frappe.get_doc("Company", company)
	terms = frappe.db.get_value("Terms and Conditions", doc.default_selling_terms, "terms") if doc.get("default_selling_terms") else None
	stages = list(pc.PAYMENT_TERMS)
	if doc.get("payment_terms"):
		stages = [t.description or t.payment_term for t in frappe.get_cached_doc("Payment Terms Template", doc.payment_terms).terms] or stages
	scope = {"Company": [], "Customer": []}
	for responsibility, category, text in site_scope(company):
		scope["Company" if responsibility == "Company" else "Customer"].append(
			"{0}: {1}".format(category, text) if category else text)
	out = {key: f[3] for key, f in FIELDS.items()}
	out.update({
		"ref_prefix": doc.abbr or "",
		"payment_stages": "\n".join(stages),
		"terms": html_to_lines(terms or site_text(company, "terms_and_conditions_text")),
		"schedule": "" if terms else html_to_lines(site_text(company, "delivery_schedule_text")),
		"about_us": about_us(company, {}) or "",
		"letter_opening": "\n".join(pc.letter_opening(company)),
		"letter_closing": "\n".join(pc.LETTER_CLOSING),
		"way_forward": "\n".join(pc.WAY_FORWARD),
		"contacts": "\n".join(" | ".join(c) for c in pc._contacts(doc)),
		"scope_company": "\n".join(scope["Company"]),
		"scope_customer": "\n".join(scope["Customer"]),
	})
	# What the textarea would post back, so an untouched field is not saved as the company's own.
	return {k: _text(v, FIELDS[k][1], strict=False) if FIELDS[k][1] in ("text", "lines") else v for k, v in out.items()}


def _text(value, kind, strict=True):
	value = str(value or "").replace("\r\n", "\n")
	if kind == "text":
		return " ".join(value.split())
	# Leading spaces mark a sub-point, so only trailing ones go.
	return "\n".join(line.rstrip() for line in value.split("\n")).strip("\n")


def check_fits(mine):
	"""The full document's pages are fixed: a section, or the letter, longer than its page
	would run into the footer. Only what the company wrote is checked."""
	from a3_sola.api import print_cover as pc

	def bullets(key):
		return lines_to_html(mine.get(key))

	def pairs(key):
		return [{"category": "", "text": line} for line in lines(mine.get(key))]

	need = pc.section_lines({
		"terms_html": bullets("terms"), "validity": "x" if mine.get("terms") else "",
		"payment_terms": lines(mine.get("payment_stages")),
		# The bank table and the payment QR, at their largest.
		"bank": [1] * 3, "bank_credentials": [1] * 4, "payment_qr": 1,
		"schedule_html": bullets("schedule"),
		# The system, panel and inverter lines, then the company's own.
		"warranty_items": [{"text": "x" * pc.TERMS_LINE_CHARS * 2, "sub": []}] * 3
			+ [{"text": line, "sub": []} for line in lines(mine.get("extra_warranty"))],
		"scope": {"company": pairs("scope_company"), "customer": pairs("scope_customer")},
		"way_forward": lines(mine.get("way_forward")),
	})
	for key, section in (("terms", "terms"), ("payment_stages", "payment"), ("schedule", "schedule"),
			("extra_warranty", "warranty"), ("scope_company", "scope_company"), ("scope_customer", "scope_customer"),
			("way_forward", "way_forward")):
		# The contacts' table under Way forward runs taller than section_lines reckons.
		if mine.get(key) and need[section] + (4 if key == "way_forward" else 0) > pc.TERMS_PAGE_LINES:
			frappe.throw(_("{0}: too long for one page of the full document. Shorten it.").format(FIELDS[key][2]))
	for row in mine.get("sections") or []:
		if pc.section_lines({"custom_sections": [{"html": lines_to_html(row["text"])}]})["extra0"] > pc.TERMS_PAGE_LINES:
			frappe.throw(_("{0}: too long for one page of the full document. Shorten it.").format(row["title"]))
	if mine.get("letter_opening") or mine.get("letter_closing"):
		letter = {"date": "01.01.2026", "to": "x" * 40, "place": "x" * 30, "dear": "Dear Sir/Madam,", "short": False,
			"intro": "x" * 70, "points": ["x" * 150] * 2, "remarks": [], "company_name": "x" * 40,
			"signatory": "x", "designation": "x", "website": "x", "phone": "x", "email": "x",
			"opening": lines(mine.get("letter_opening")) or list(pc.LETTER_OPENING),
			"closing": lines(mine.get("letter_closing")) or list(pc.LETTER_CLOSING)}
		if pc._letter_height(letter, pc.LETTER_MIN_PT) > pc.LETTER_ROOM_PT:
			frappe.throw(_("The covering letter is too long for one page. Shorten its opening or closing."))


def _sections(value):
	"""[{"title", "text"}]: the company's own sections, in the order they print."""
	value = frappe.parse_json(value) if isinstance(value, str) else value
	if not isinstance(value, list):
		frappe.throw(_("Your own sections could not be read. Reload the page and try again."))
	out = []
	for row in value:
		title, text = _text(row.get("title"), "text"), _text(row.get("text"), "lines")
		if not title and not text:
			continue
		if not title or not text:
			frappe.throw(_("Your own sections: each needs a heading and at least one point."))
		if "<" in title + text or ">" in title + text:
			frappe.throw(_("Your own sections: the characters < and > cannot be used."))
		if len(title) > 100 or len(text) > TEXT_LIMIT:
			frappe.throw(_("Your own sections: {0} is too long.").format(title[:40]))
		out.append({"title": title, "text": text})
	if len(out) > SECTION_LIMIT:
		frappe.throw(_("Your own sections: {0} at most.").format(SECTION_LIMIT))
	return out


def clean(data, builtin, layout="short"):
	"""`data` (the posted form) validated; only what differs from `builtin`."""
	from a3_sola.api.portal_share import bad_placeholders

	out = {}
	for key, (_k, kind, label, _default, extra) in FIELDS.items():
		if key not in data:
			continue
		value = data[key]
		if kind == "bool":
			value = 1 if cint(value) else 0
		elif kind == "int":
			value = builtin[key] if str(value).strip() == "" else cint(value)
			if not extra[0] <= value <= extra[1]:
				frappe.throw(_("{0}: enter a number from {1} to {2}.").format(label, extra[0], extra[1]))
		elif kind == "colour":
			value = str(value).lower()
			if not re.fullmatch(r"#[0-9a-f]{6}", value):
				frappe.throw(_("{0}: pick a colour.").format(label))
		elif kind == "choice":
			if value not in [o[0] for o in extra]:
				frappe.throw(_("{0}: choose one of the options.").format(label))
		elif kind == "sections":
			value = _sections(value)
		else:
			value = _text(value, kind)
			if not value or value == builtin[key]:
				continue  # emptied or untouched: the built-in
			if "<" in value or ">" in value:
				frappe.throw(_("{0}: the characters < and > cannot be used.").format(label))
			if len(value) > (LINE_LIMIT if kind == "text" else TEXT_LIMIT):
				frappe.throw(_("{0}: this text is too long.").format(label))
			if isinstance(extra, tuple):
				try:
					bad = bad_placeholders(value, extra)
				except ValueError:
					bad = ["{ or }"]
				if bad:
					frappe.throw(_("{0}: only {1} can be used in braces.").format(label, ", ".join("{%s}" % p for p in extra)))
		if value != builtin[key]:
			out[key] = value
	for page in about_pages(out.get("about_us")):
		if sum(-(-len(t) // ABOUT_LINE_CHARS) + 0.4 for _kind, t in page) > ABOUT_PAGE_LINES:
			frappe.throw(_("About Us: a page is too long to print. Add a line of --- to start a new page."))
	if len(lines(out.get("contacts"))) > 3:
		frappe.throw(_("Contacts: three at most."))
	if layout == "long":
		check_fits(out)
	return out


def _clean_bank(data):
	out = {}
	for field, label in BANK_FIELDS:
		if field in (data or {}):
			value = _text(data[field], "text")
			if "<" in value or ">" in value or len(value) > 140:
				frappe.throw(_("{0}: up to 140 characters, without < or >.").format(label))
			out[field] = value
	return out


def _session_company():
	require_admin()
	company = _company()
	if not company:
		frappe.throw(_("Choose a company first."))
	return company


def layout_of(company):
	from a3_sola.api.print_cover import prints_as_prime

	return "short" if prints_as_prime(company) else "long"


def page(company):
	builtin, mine = defaults(company), dict(own(company))
	# The page holds the sections as JSON in one field.
	builtin["sections"] = "[]"
	if "sections" in mine:
		mine["sections"] = json.dumps(mine["sections"], ensure_ascii=False)
	def field(layout, key, kind, label, _default, extra, only=None):
		return {"key": key, "type": kind, "label": label, "value": mine.get(key, builtin[key]), "default": builtin[key],
			"extra": extra, "layout": only or layout,
			"placeholders": extra if kind == "text" and isinstance(extra, tuple) else ()}

	sections = [{"title": title, "layout": layout,
		"custom": any(k in mine for k in [f[0] for f in fields] + [show]),
		"show": {"key": show, "value": mine.get(show, 1)} if show else None,
		"fields": [field(layout, *f) for f in fields]} for title, layout, show, fields in SCHEMA]
	bank = frappe.db.get_value("Company", company, [f for f, _l in BANK_FIELDS], as_dict=True) or {}
	from a3_sola.api import letterhead

	return {"sections": sections, "images": letterhead.images(company), "layout": layout_of(company), "documents": documents(company),
		"bank": [{"key": f, "label": label, "value": bank.get(f) or ""} for f, label in BANK_FIELDS]}


def documents(company):
	"""The company's latest documents the preview can be drawn from, newest first."""
	out = []
	for doctype, label in (("Quotation", "Quotation"), ("Solar Proposal", "Proposal"), ("Solar Design Estimate", "Design estimate")):
		if frappe.has_permission(doctype, "read"):
			out += [{"value": "{0}|{1}".format(doctype, n), "label": "{0} {1}".format(label, n)} for n in
				frappe.get_list(doctype, filters={"company": company, "docstatus": ["<", 2]}, pluck="name",
					order_by="creation desc", limit_page_length=5)]
	return out


def _set_layout(company, layout):
	"""The layout as the company's default print formats; letter heads and other rows stay."""
	from a3_sola.api.print_formats import FIELD as FORMATS

	doc = frappe.get_doc("Company", company)
	for doctype, print_format in LAYOUTS[layout].items():
		rows = [r for r in doc.get(FORMATS) or [] if r.document_type == doctype]
		current = next((r for r in rows if r.is_default), rows[0] if rows else None)
		target = next((r for r in rows if r.print_format == print_format), None) or doc.append(FORMATS, {
			"document_type": doctype, "print_format": print_format,
			"print_letter_head": current.print_letter_head if current else None})
		for r in rows:
			r.is_default = 0
		target.is_default = 1
	doc.flags.ignore_permissions = True
	doc.save()


def _form(company, values, layout, bank):
	data = frappe.parse_json(values) if isinstance(values, str) else (values or {})
	bank = frappe.parse_json(bank) if isinstance(bank, str) else (bank or {})
	if layout not in LAYOUTS:
		frappe.throw(_("Choose a layout."))
	return clean(data, defaults(company), layout), _clean_bank(bank)


@frappe.whitelist(methods=["POST"])
def save(values=None, layout=None, bank=None):
	company = _session_company()
	mine, account = _form(company, values, layout, bank)
	if layout != layout_of(company):
		_set_layout(company, layout)
	frappe.db.set_value("Company", company, FIELD, json.dumps(mine, ensure_ascii=False) if mine else None)
	stored = frappe.db.get_value("Company", company, [f for f, _l in BANK_FIELDS], as_dict=True) or {}
	changed = {k: v for k, v in account.items() if v != (stored.get(k) or "")}
	if changed:
		frappe.db.set_value("Company", company, changed)
	return page(company)


@frappe.whitelist(methods=["POST"])
def preview(document, values=None, layout=None, bank=None):
	"""The PDF of `document` ("doctype|name") as the unsaved form would print it. Saves nothing."""
	company = _session_company()
	doctype, _sep, name = (document or "").partition("|")
	if doctype not in ("Quotation", "Solar Proposal", "Solar Design Estimate"):
		frappe.throw(_("Choose a document to preview."))
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if doc.company != company:
		frappe.throw(_("That document belongs to another company."), frappe.PermissionError)
	mine, account = _form(company, values, layout, bank)
	frappe.flags.a3s_quotation_draft = {"company": company, "own": mine, "layout": layout, "bank": account}
	try:
		content = render(doc)
	finally:
		frappe.flags.a3s_quotation_draft = None
	frappe.local.response.filename = "quotation-preview.pdf"
	frappe.local.response.filecontent = content
	frappe.local.response.type = "pdf"


def render(doc):
	"""The PDF of `doc` in its company's layout."""
	from a3_sola.api import portal_estimate

	if doc.doctype == "Solar Design Estimate":
		return portal_estimate.estimate_pdf(doc)
	frappe.flags.ignore_print_permissions = True  # read is checked by the caller
	try:
		return frappe.get_print(doc.doctype, doc.name, LAYOUTS[layout_of(doc.company)][doc.doctype], as_pdf=True)
	finally:
		frappe.flags.ignore_print_permissions = False
