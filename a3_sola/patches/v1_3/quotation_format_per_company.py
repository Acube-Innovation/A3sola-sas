"""Each company words its own quotation (Administration > Quotation Format). The short layout's
built-ins now name no company, so Prime keeps what it printed until now as its own."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api.quotation_format import FIELD
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS

PRIME = {
	"ref_prefix": "PE",
	"validity_text": "This Offer / Proposal are valid till {date}.",
	"subsidy_note": "Subsidy Rs {amount} will be credit on customer bank account.",
	"inverter_years": 10,
	"module_years": 12,
	"payment_stages": "Downpayment against purchase order.\n70% before material delivery.\n30% after completion of work.",
}


def execute():
	create_custom_fields({"Company": [f for f in PLATFORM_CUSTOM_FIELDS["Company"] if f["fieldname"] == FIELD]},
		ignore_validate=True)
	if frappe.db.exists("Company", "PRIME ENTERPRISES") and not frappe.db.get_value("Company", "PRIME ENTERPRISES", FIELD):
		frappe.db.set_value("Company", "PRIME ENTERPRISES", FIELD, json.dumps(PRIME), update_modified=False)
