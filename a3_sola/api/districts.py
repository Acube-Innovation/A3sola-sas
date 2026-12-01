# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A district as the Indian District it means.

An Indian District is named "Kottayam, Kerala", but a district typed in, read off an
Aadhaar card or a KSEB bill, or brought over from elsewhere may say just "KOTTAYAM" or
"Dist. Kottayam". Frappe refuses such a value outright ("Could not find District:
KOTTAYAM"), so a record turns it into the district's own name before its links are checked.
"""

import re

import frappe

DISTRICT = "Indian District"


def resolve(value, state=None):
	"""The Indian District `value` names, in `state` when given - else `value` unchanged, for
	Frappe to refuse as before. "KOTTAYAM", "kottayam, kerala" and "Dist. Kottayam" are all
	"Kottayam, Kerala"."""
	text = (value or "").strip() if isinstance(value, str) else value
	if not text or not isinstance(text, str):
		return value
	# Already a district - kept as the record spells its name.
	exact = frappe.db.get_value(DISTRICT, text)
	if exact:
		return exact
	name = re.sub(r"(?i)^dist(?:rict)?\.?\s*:?\s*", "", text).strip(" ,.-")
	# "Kottayam, Kerala" in other letters, or with its state written out differently.
	if "," in name:
		name = name.split(",", 1)[0].strip()
	if not name:
		return value
	for filters in ([{"district_name": name, "state": state}] if state else []) + [{"district_name": name}]:
		found = frappe.get_all(DISTRICT, filters=filters, pluck="name", limit=2)
		if len(found) == 1:
			return found[0]
	return value


def tidy(doc, pairs):
	"""Each (district field, state field) of `doc` set to the district it names."""
	for district_field, state_field in pairs:
		value = doc.get(district_field)
		if value:
			resolved = resolve(value, doc.get(state_field))
			if resolved != value:
				doc.set(district_field, resolved)
