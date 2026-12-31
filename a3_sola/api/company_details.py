# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Company Details: a company's admin keeps its profile, address, images, bank
accounts / QR scanners and support contacts. Accounting and stock settings stay on the desk."""

import frappe
from frappe import _
from frappe.utils import cint, getdate, strip_html, validate_email_address

from a3_sola.api import letterhead, outreach
from a3_sola.api.quotation_format import _session_company, _text
from a3_sola.overrides.company import PAYEE_OF

ROUTE = "/a3solaportal/company-details"
#: (card, hint, [(Company field, type, label)])
CARDS = (
	("Profile", "", [
		("tax_id", "text", "Tax ID"), ("phone_no", "text", "Phone"),
		("email", "email", "Email"), ("website", "text", "Website"), ("fax", "text", "Fax"),
		("date_of_establishment", "date", "Date of establishment"), ("date_of_incorporation", "date", "Date of incorporation"),
		("date_of_commencement", "date", "Date of commencement"), ("company_description", "lines", "About the company"),
		("registration_details", "lines", "Registration details"),
	]),
	("Tax", "", [("payee_pan", "text", "PAN"), ("payee_gstin", "text", "GSTIN")]),
	("Registered portal vendor", "Named on DISCOM and bank paperwork. Fill the name, address and MNRE number together, or leave all three empty.", [
		("registered_vendor_name", "text", "Vendor name"), ("mnre_vendor_registration_no", "text", "MNRE registration number"),
		("national_portal_vendor_id", "text", "National portal vendor ID"), ("registered_vendor_contact", "text", "Contact number"),
		("registered_vendor_email", "email", "Email"), ("registered_vendor_address", "lines", "Address"),
	]),
	("Executing EPC", "Fill the name, address and contact number together, or leave all three empty.", [
		("epc_name", "text", "EPC name"), ("epc_contact_no", "text", "Contact number"), ("epc_email", "email", "Email"),
		("epc_authorised_signatory", "text", "Authorised signatory"), ("epc_signatory_designation", "text", "Signatory designation"),
		("epc_address", "lines", "Address"),
	]),
	("Proposal follow-up", "Days after a proposal is sent for First Contact, 24hr Nudge, Value/ROI and Breakup/Close.", [
		("a3s_followup_days", "text", "Days (four, separated by commas)"),
	]),
	("Customer care", "", [("google_review_url", "url", "Google review link")]),
)
FIELDS = {f[0]: f for _card, _hint, fields in CARDS for f in fields}
ADDRESS = (("address_line1", "Address line 1"), ("address_line2", "Address line 2"), ("city", "City"), ("state", "State"), ("pincode", "PIN code"))
CONTACT = ("contact_type", "person_name", "designation", "mobile_no", "email_id", "available_hours")
#: Upload kind: (Company field, private). A QR has no field of its own: it goes on its bank row.
IMAGES = {"signature": ("epc_signature_image", 1), "stamp": ("company_stamp_image", 1), "qr": (None, 0)}


def _value(value, kind, label):
	value = _text(value, "lines" if kind == "lines" else "text")
	if "<" in value or ">" in value:
		frappe.throw(_("{0}: the characters < and > cannot be used.").format(label))
	if len(value) > (2000 if kind == "lines" else 140):
		frappe.throw(_("{0}: this text is too long.").format(label))
	if value and kind == "email" and not validate_email_address(value):
		frappe.throw(_("{0}: enter a valid email address.").format(label))
	if value and kind == "url" and not value.startswith(("https://", "http://")):
		frappe.throw(_("{0}: start the link with https://").format(label))
	return str(getdate(value)) if value and kind == "date" else value


def _shown(doc, field, kind):
	value = str(doc.get(field) or "")
	if field == "a3s_followup_days" and not value:
		return ", ".join(str(d) for d in outreach.FOLLOWUP_DAYS)
	# The description is a Text Editor field on the desk; the page shows its words.
	return strip_html(value).strip() if field == "company_description" else value


def _address_name(company):
	from frappe.contacts.doctype.address.address import get_default_address

	return get_default_address("Company", company)


def page(company):
	from a3_sola.api.documents import image_src

	doc = frappe.get_doc("Company", company)
	name = _address_name(company)
	address = frappe.db.get_value("Address", name, [f for f, _l in ADDRESS], as_dict=True) if name else {}
	accounts = [{**{f: r.get(f) or "" for f in PAYEE_OF}, "qr_image": r.qr_image or "", "is_default": cint(r.is_default)}
		for r in doc.get("a3s_payment_accounts")]
	if not accounts:
		# The one bank and QR the company has from before, as the first row.
		row = {f: doc.get(target) or "" for f, target in PAYEE_OF.items()}
		row["qr_image"] = doc.get("payment_qr_code") or ""
		if any(row.values()):
			accounts = [{**row, "is_default": 1}]
	return {
		"cards": [{"title": title, "hint": hint, "fields": [{"key": k, "type": kind, "label": label, "value": _shown(doc, k, kind)}
			for k, kind, label in fields]} for title, hint, fields in CARDS],
		"fixed": [("Company name", doc.company_name), ("Abbreviation", doc.abbr), ("Currency", doc.default_currency), ("Country", doc.country)],
		"address": [{"key": f, "label": label, "value": (address or {}).get(f) or ""} for f, label in ADDRESS],
		"images": [{"kind": "logo", "label": "Logo", "url": doc.company_logo or "", "src": doc.company_logo or ""}]
			+ [{"kind": kind, "label": kind.title(), "url": doc.get(field) or "", "src": image_src(doc.get(field))}
				for kind, (field, _private) in IMAGES.items() if field],
		"accounts": accounts,
		"contacts": [{f: r.get(f) or "" for f in CONTACT} for r in
			sorted(doc.get("support_contacts"), key=lambda r: (cint(r.display_order), r.idx))],
		"contact_types": frappe.get_meta("Company Support Contact").get_field("contact_type").options.split("\n"),
	}


def _check_qr(company, url, kept):
	"""Only an image already this company's: the URL goes into its printed PDFs."""
	if url and url not in kept and not frappe.db.exists("File",
			{"file_url": url, "attached_to_doctype": "Company", "attached_to_name": company}):
		frappe.throw(_("Upload the QR code again."), frappe.PermissionError)
	return url or None


def _accounts(doc, rows):
	kept = {r.qr_image for r in doc.get("a3s_payment_accounts")} | {doc.get("payment_qr_code")}
	out = []
	for row in rows[:20]:
		clean = {f: _value(row.get(f), "text", _("Bank account")) for f in PAYEE_OF}
		clean["qr_image"] = _check_qr(doc.name, row.get("qr_image"), kept)
		clean["is_default"] = cint(row.get("is_default"))
		out.append(clean)
	return out


def _contacts(rows):
	out = []
	for number, row in enumerate(rows[:20], 1):
		clean = {f: _value(row.get(f), "email" if f == "email_id" else "text", _("Support contact")) for f in CONTACT}
		if not clean["person_name"]:
			frappe.throw(_("Support contact {0}: enter a name.").format(number))
		out.append({**clean, "display_order": number})
	return out


def _save_address(doc, data):
	name = _address_name(doc.name)
	values = {f: _value(data.get(f), "text", label) for f, label in ADDRESS}
	if not any(values.values()):
		if name:
			frappe.throw(_("The address cannot be emptied. Correct it instead."))
		return
	if not values["address_line1"] or not values["city"]:
		frappe.throw(_("Address: enter at least line 1 and the city."))
	address = frappe.get_doc("Address", name) if name else frappe.new_doc("Address")
	if not name:
		address.update({"address_title": doc.company_name, "address_type": "Billing", "country": doc.country,
			"is_primary_address": 1, "links": [{"link_doctype": "Company", "link_name": doc.name}]})
	elif all((address.get(f) or "") == v for f, v in values.items()):
		return
	address.update(values)
	address.flags.ignore_permissions = True
	address.save()


@frappe.whitelist(methods=["POST"])
def save(values=None, address=None, accounts=None, contacts=None):
	company = _session_company()
	doc = frappe.get_doc("Company", company)
	doc.load_doc_before_save()
	values = frappe.parse_json(values) or {}
	for key, (_k, kind, label) in FIELDS.items():
		# Only what changed: an older value the page would refuse does not block the rest.
		if key in values and _text(values[key], "lines") != _text(_shown(doc, key, kind), "lines"):
			doc.set(key, _value(values[key], kind, label) or None)
	if accounts is not None:
		rows = _accounts(doc, frappe.parse_json(accounts))
		doc.set("a3s_payment_accounts", rows)
		if not rows:
			for target in (*PAYEE_OF.values(), "payment_qr_code"):
				doc.set(target, None)
	if doc.a3s_followup_days and not outreach.parse_days(doc.a3s_followup_days):
		frappe.throw(_("Follow-up days: enter four numbers, none smaller than the one before, such as 0, 1, 3, 7."))
	days_changed = doc.has_value_changed("a3s_followup_days")
	if contacts is not None:
		doc.set("support_contacts", _contacts(frappe.parse_json(contacts)))
	doc.flags.ignore_permissions = True
	doc.save()
	if address is not None:
		_save_address(doc, frappe.parse_json(address))
	if days_changed:
		for lead in frappe.get_all("Lead", {"company": company, "a3s_followup_stage": ["is", "set"]}, pluck="name"):
			outreach.refresh_lead(lead)
	return page(company)


@frappe.whitelist(methods=["POST"])
def upload(kind):
	company = _session_company()
	if kind not in IMAGES:
		frappe.throw(_("Choose what you are uploading."))
	sent = (frappe.request.files or {}).get("file") if frappe.request else None
	if not sent:
		frappe.throw(_("No file was sent."))
	content = sent.stream.read(letterhead.MAX_BYTES + 1)
	field, private = IMAGES[kind]
	file = frappe.get_doc({"doctype": "File", "content": content, "is_private": private,
		"file_name": "{0}-{1}.{2}".format(kind, frappe.generate_hash(length=10), letterhead.extension(content)),
		"attached_to_doctype": "Company", "attached_to_name": company}).insert(ignore_permissions=True)
	if field:
		frappe.db.set_value("Company", company, field, file.file_url)
	from a3_sola.api.documents import image_src

	return {"url": file.file_url, "src": image_src(file.file_url) if private else file.file_url}


@frappe.whitelist(methods=["POST"])
def remove(kind):
	company = _session_company()
	field = IMAGES.get(kind, (None,))[0]
	if not field:
		frappe.throw(_("Choose what you are removing."))
	frappe.db.set_value("Company", company, field, None)
	return {"url": "", "src": ""}
