"""Company > Proposal Series Prefix: a company's own proposal prefix (solar_proposal.series_prefix)."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.setup.custom_fields import CUSTOM_FIELDS


def execute():
	create_custom_fields({"Company": [f for f in CUSTOM_FIELDS["Company"] if f["fieldname"] == "a3s_proposal_series_prefix"]}, update=True)
	frappe.clear_cache(doctype="Company")
