# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""What the subsidy eligibility check's report says about the customer, point by point, from
what the documents read (api/document_evidence) and the customer's record:

1. the name - the same on the Aadhaar card, the KSEB bill and the bank proof;
2. the proposed system against the connected load;
3. the age - a bank loan is hard above 65 and seldom given above 70: add a co-applicant;
4. feasibility - the grid balance the section office confirmed: under 30% the chance of
   feasibility is low, so Form 1 goes in at once;
5. the tariff - the subsidy is for LT-I domestic connections only;
6. the address - the Aadhaar card's against the KSEB bill's.

Each point is {"point", "status", "value", "advice"}: status "ok", "warn" (act on it), "bad"
(stands in the way of the subsidy or the loan) or "unknown" (not read or not recorded).
"""

import re

import frappe
from frappe.utils import getdate, today

#: Loan age limits: a co-applicant from LOAN_AGE, little chance of a loan above LOAN_AGE_MAX.
LOAN_AGE, LOAN_AGE_MAX = 65, 70
#: Grid balance (%) under which feasibility is unlikely.
LOW_FEASIBILITY = 30
#: The domestic tariff the subsidy is for.
DOMESTIC_TARIFF = "LT-I"
#: Words an address carries that say nothing of where it is.
ADDRESS_NOISE = {"house", "h", "no", "po", "p", "o", "post", "near", "dist", "district", "kerala", "india", "the", "s", "d", "w", "c"}


def _point(point, status, value, advice=""):
	return {"point": point, "status": status, "value": value, "advice": advice}


def _read(documents, document_types, field):
	"""(value, document) of the first document of these types that read the field."""
	for d in documents:
		if d["document_type"] in document_types and d["fields"].get(field) not in (None, ""):
			return d["fields"][field], d["document"]
	return None, None


def _name(found):
	detail = next((d for d in found["details"] if d["field"] == "consumer_name"), None)
	if not detail:
		return _point("Name", "unknown", "Not read from the documents yet.")
	seen = []
	for v in detail["values"]:
		if (v["value"], v["document"]) not in [(x["value"], x["document"]) for x in seen]:
			seen.append(v)
	said = "; ".join("{0} ({1})".format(v["value"], v["document"]) for v in seen)
	if detail["conflict"]:
		return _point("Name", "bad", said, "The name differs between the documents. Have the customer correct the document that "
			"differs - KSEB name change, Aadhaar update or bank account name - before the subsidy application.")
	if detail["record_differs"]:
		return _point("Name", "warn", said + "; on the record: " + detail["record"], "Correct the customer's record to the name on the documents.")
	if len(detail["values"]) < 2:
		return _point("Name", "unknown", said, "Only one document gave the name: read the others to compare.")
	return _point("Name", "ok", said)


def _load(found):
	load = found.get("load")
	if not load:
		return _point("Connected load", "unknown", "The proposed capacity or the connected load is not known yet.")
	value = "Proposed {0} kW ({1}); connected load {2} kW ({3})".format(load["capacity_kw"], load["capacity_from"], load["load_kw"], load["load_from"])
	if load["ok"]:
		return _point("Connected load", "ok", value)
	return _point("Connected load", "bad", value, "The system is {0} W over the connected load. Apply to KSEB for load enhancement "
		"now, or make the system smaller: commissioning waits on it.".format(load["over_w"]))


def _age(found, record):
	born, source = _read(found["documents"], ("Aadhaar Front",), "date_of_birth")
	if not born and record is not None and record.get("date_of_birth"):
		born, source = record.date_of_birth, "customer's record"
	if not born:
		return _point("Age (bank loan)", "unknown", "No date of birth read yet.", "Read the Aadhaar card to check the age for a bank loan.")
	try:
		born = getdate(born)
	except Exception:
		return _point("Age (bank loan)", "unknown", "Date of birth not readable: {0}.".format(born))
	now = getdate(today())
	age = now.year - born.year - ((now.month, now.day) < (born.month, born.day))
	value = "{0} years (born {1}, {2})".format(age, born.strftime("%d-%m-%Y"), source)
	if age > LOAN_AGE_MAX:
		return _point("Age (bank loan)", "bad", value, "Above {0}: a bank loan in the customer's name is unlikely. Take the loan with a "
			"younger co-applicant (a son or daughter), or plan for direct payment.".format(LOAN_AGE_MAX))
	if age >= LOAN_AGE:
		return _point("Age (bank loan)", "warn", value, "{0} or above: add a co-applicant to the loan application.".format(LOAN_AGE))
	return _point("Age (bank loan)", "ok", value)


def _feasibility(check):
	text = (check.get("grid_balance_available") or "").strip()
	number = re.search(r"\d+(?:\.\d+)?", text.replace(",", ""))
	if not number:
		return _point("Feasibility (grid balance)", "unknown", text or "Not recorded.",
			"Ask the section office for the transformer's grid balance and record it on the check.")
	balance = float(number.group())
	value = text if "%" in text else "{0:g}%".format(balance)
	if balance < LOW_FEASIBILITY:
		return _point("Feasibility (grid balance)", "warn", value, "Below {0}%: the chance of getting feasibility is low. Submit Form 1 "
			"at once, before the balance is taken.".format(LOW_FEASIBILITY))
	return _point("Feasibility (grid balance)", "ok", value)


def _tariff(found, record):
	from a3_sola.solar_crm.doctype.kseb_tariff_category.kseb_tariff_category import kseb_code

	written, source = _read(found["documents"], ("KSEB Bill",), "tariff_category")
	if not written and record is not None and record.get("tariff_category"):
		written, source = record.tariff_category, "customer's record"
	if not written:
		return _point("Tariff", "unknown", "Not read from the KSEB bill yet.", "The subsidy is for LT-I (domestic) connections: read the KSEB bill.")
	code = kseb_code(written) or written
	value = "{0} ({1})".format(code, source)
	if code != DOMESTIC_TARIFF:
		return _point("Tariff", "bad", value, "The PM Surya Ghar subsidy is only for LT-I domestic connections. Have KSEB change the "
			"tariff to LT-I before applying, or the subsidy will be refused.")
	return _point("Tariff", "ok", value)


def _words(*parts):
	text = " ".join(str(p or "") for p in parts).lower()
	return {w for w in re.findall(r"[a-z0-9]+", text) if w not in ADDRESS_NOISE and len(w) > 1}


def _address(found):
	docs = found["documents"]
	card = {f: _read(docs, ("Aadhaar Front", "Aadhaar Back"), f)[0] for f in
		("permanent_address_line1", "permanent_address_line2", "permanent_city", "permanent_district", "permanent_pincode")}
	bill = {f: _read(docs, ("KSEB Bill",), f)[0] for f in ("site_address_line1", "site_address_line2", "site_district")}
	if not any(card.values()) or not any(bill.values()):
		return _point("Address", "unknown", "The Aadhaar card's and the KSEB bill's addresses are not both read yet.")
	card_text = ", ".join(str(v) for v in card.values() if v)
	bill_text = ", ".join(str(v) for v in bill.values() if v)
	value = "Aadhaar: {0}. KSEB bill: {1}.".format(card_text, bill_text)
	district_differs = card["permanent_district"] and bill["site_district"] and \
		_words(card["permanent_district"]) != _words(bill["site_district"])
	a, b = _words(card["permanent_address_line1"], card["permanent_address_line2"], card["permanent_city"]), \
		_words(bill["site_address_line1"], bill["site_address_line2"])
	shared = len(a & b) / min(len(a), len(b)) if a and b else 1
	if district_differs or shared < 0.5:
		return _point("Address", "warn", value, "The address on the Aadhaar card differs from the KSEB bill's. Confirm the installation "
			"address with the customer, and have the Aadhaar address updated if the subsidy portal asks for it to match.")
	return _point("Address", "ok", value)


def analysis(check, found):
	"""The report's points, in the order the sales team reads them."""
	from a3_sola.api.document_evidence import _record

	_doctype, record = _record(check)
	return [_name(found), _load(found), _age(found, record), _feasibility(check), _tariff(found, record), _address(found)]
