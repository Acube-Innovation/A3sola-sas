# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Purchase Invoice print without its stock noise: the columns that are 0 on every row (received,
rejected, margin, discount and weight) and the fields nobody reads on a supplier bill."""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

ZERO_HIDDEN = {
	"Purchase Invoice Item": ("received_qty", "rejected_qty", "rate_with_margin", "discount_amount",
		"distributed_discount_amount", "weight_per_unit", "total_weight"),
}
ALWAYS_HIDDEN = {
	"Purchase Invoice Item": ("stock_uom_rate",),
	"Purchase Invoice": ("update_outstanding_for_self", "update_billed_amount_in_purchase_receipt", "tax_withholding_net_total", "supplier_group"),
}


def execute():
	for doctype, fields in ZERO_HIDDEN.items():
		for field in fields:
			make_property_setter(doctype, field, "print_hide_if_no_value", 1, "Check", validate_fields_for_doctype=False)
	for doctype, fields in ALWAYS_HIDDEN.items():
		for field in fields:
			make_property_setter(doctype, field, "print_hide", 1, "Check", validate_fields_for_doctype=False)
	frappe.clear_cache(doctype="Purchase Invoice")
	frappe.clear_cache(doctype="Purchase Invoice Item")
