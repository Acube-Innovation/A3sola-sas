# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""What the partner roles - and the staff who write proposals - may do on ERPNext's own doctypes. Idempotent; run on every migrate.

The app's doctypes carry the Solar Dealer and Solar Contractor Partner rows in their JSON.
Lead, Customer, Quotation and Sales Order belong to ERPNext, so their grants are Custom DocPerms - and the
copy first is not optional: the moment a doctype has any Custom DocPerm, Frappe stops reading
its standard ones (as install_projects.grant_project_financial_access explains).

Which records a partner sees is api/partner_scope's business, not this one's.
"""

import frappe

from a3_sola.api.partner_scope import DEALER

#: doctype -> rights at permlevel 0. Nothing on bills, payments, stock or costing.
DEALER_GRANTS = {
	"Lead": {"read": 1, "write": 1, "create": 1, "print": 1},
	"Customer": {"read": 1, "write": 1, "create": 1, "print": 1},
	"Quotation": {"read": 1, "write": 1, "create": 1, "submit": 1, "print": 1},
	# Raised from his own submitted quotation; he may cancel or delete his customers' orders too.
	"Sales Order": {"read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1, "delete": 1, "print": 1},
	# Read only: the quotation reads its items' details from the catalogue.
	"Item": {"read": 1, "select": 1},
	# Read only: the quotation renders its customer's address (ERPNext's set_address_details).
	"Address": {"read": 1},
	# The quotation loads its tax template's lines (ERPNext's get_taxes_and_charges needs select).
	"Sales Taxes and Charges Template": {"select": 1, "read": 1},
	# Picked only: the quotation names its customer's receivable account.
	"Account": {"select": 1, "read": 0},
}


#: The staff who may write a Solar Proposal raise its quotation and order from the portal's Next
#: steps too - without ERPNext's own Sales User role, which a hand-picked set of roles may lack.
PROPOSAL_ROLES = ("Solar CRM Manager", "Solar Sales Manager", "Solar Sales Executive")


def setup():
	from frappe.permissions import setup_custom_perms

	for role in (DEALER, *PROPOSAL_ROLES):
		if not frappe.db.exists("Role", role):
			continue
		for doctype, rights in DEALER_GRANTS.items():
			setup_custom_perms(doctype)
			name = frappe.db.get_value("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0})
			if name:
				frappe.db.set_value("Custom DocPerm", name, rights)
			else:
				frappe.get_doc({"doctype": "Custom DocPerm", "parent": doctype, "parenttype": "DocType",
					"parentfield": "permissions", "role": role, "permlevel": 0, **rights}).insert(ignore_permissions=True)
			frappe.clear_cache(doctype=doctype)
