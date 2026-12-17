# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Share messages: a company's admin words the WhatsApp and email texts its
documents go out with - each message and email subject, and the signature under them all.

Kept on the Company (portal_share.FIELD, JSON), only where they differ from the built-in
texts in api/portal_share, which stay the default. A text may use only its own {placeholders}:
checked here on save, and again when it is sent (portal_share._fill)."""

import json

import frappe
from frappe import _

from a3_sola.api import portal_share as share
from a3_sola.api.portal_users import _company, require_admin

ROUTE = "/a3solaportal/share-messages"
#: Longest text kept; a WhatsApp link carries the message in its URL.
LIMIT = 4000
#: What each placeholder becomes, shown beside the texts.
PLACEHOLDERS = {
	"name": "the customer's or supplier's name",
	"number": "the document's number",
	"amount": "its total, where it has one",
	"company": "your company's name",
	"sender": "the name of the person sharing",
	"phone": "their mobile number",
	"document": "where the PDF line goes - keep it in every message",
	"kind": "the work order's kind",
	"project": "the project",
	"place": "the customer and city",
	"list": "the purchase list's name",
}


def page(company):
	"""The page's texts: each message, its subject and the signature, as the company has them."""
	own = share.stored(company)
	t = share.texts(company)
	kinds = [{
		"key": key, "title": title,
		"message": t[key]["message"], "subject": t[key]["subject"],
		"default_message": share.MESSAGES[key], "default_subject": share.SUBJECTS[key],
		"placeholders": list(share.COMMON + extra), "custom": bool(own.get(key)),
	} for key, (title, extra) in share.KINDS.items()]
	return {
		"kinds": kinds,
		"signature": t["signature"], "default_signature": share.SIGNATURE,
		"signature_placeholders": list(share.SIGNATURE_FIELDS), "signature_custom": bool(own.get("signature")),
		"hints": PLACEHOLDERS,
	}


def _check(label, text, allowed, need_document=False):
	"""`text` cleaned, or a throw naming what is wrong with it."""
	text = (text or "").replace("\r\n", "\n").strip()
	if len(text) > LIMIT:
		frappe.throw(_("{0}: keep it under {1} characters.").format(label, LIMIT))
	try:
		bad = share.bad_placeholders(text, allowed)
	except ValueError:
		frappe.throw(_("{0}: a {{ or }} stands alone. Write {{{{ or }}}} for a brace itself.").format(label))
	if bad:
		frappe.throw(_("{0}: {1} cannot be used here. Use {2}.").format(
			label, ", ".join("{" + b + "}" for b in bad), ", ".join("{" + a + "}" for a in allowed)))
	if need_document and "{document}" not in text:
		frappe.throw(_("{0}: keep {{document}} in the message - it is where the PDF line goes.").format(label))
	return text


@frappe.whitelist(methods=["POST"])
def save(texts=None):
	"""Keep the session company's texts: `texts` is {kind: {message, subject}, signature}. A text
	left empty or as the built-in one goes back to following the built-in."""
	require_admin()
	company = _company()
	if not company:
		frappe.throw(_("Choose a company first."))
	data = frappe.parse_json(texts) if isinstance(texts, str) else (texts or {})
	out = {}
	for key, (title, extra) in share.KINDS.items():
		row = data.get(key) if isinstance(data.get(key), dict) else {}
		allowed = share.COMMON + extra
		message = _check(title, row.get("message"), allowed, need_document=True) if (row.get("message") or "").strip() else ""
		subject = " ".join(_check(_("{0} subject").format(title), row.get("subject"), allowed).split())
		mine = {}
		if message and message != share.MESSAGES[key].strip():
			mine["message"] = message
		if subject and subject != share.SUBJECTS[key]:
			mine["subject"] = subject
		if mine:
			out[key] = mine
	signature = _check(_("Signature"), data.get("signature"), share.SIGNATURE_FIELDS)
	if signature and signature != share.SIGNATURE.strip():
		out["signature"] = signature
	frappe.db.set_value("Company", company, share.FIELD, json.dumps(out, ensure_ascii=False) if out else None)
	return page(company)
