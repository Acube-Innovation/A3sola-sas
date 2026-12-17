# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Platform custom fields: the tenant stamp.

Two fields, both read-only, both doing the same job from opposite ends. A Company knows
which tenant it belongs to, and a User knows which tenant they belong to - so any record's
company resolves to a tenant in one hop, and the seat-quota hook is an O(1) lookup rather
than a join through User Permission.

Read-only in the desk on purpose. Editing either of these by hand is how a user ends up
counted against one tenant's quota while holding another tenant's User Permission.
"""

PLATFORM_CUSTOM_FIELDS = {
	"Company": [
		{
			"fieldname": "a3_sola_tenant",
			"label": "Tenant",
			"fieldtype": "Link",
			"options": "Tenant",
			"read_only": 1,
			"insert_after": "company_name",
			"no_copy": 1,
			"description": "The provisioned tenant this company belongs to. Set by provisioning.",
		},
		{
			"fieldname": "a3s_own_catalogue",
			"label": "Own Product Catalogue",
			"fieldtype": "Check",
			"insert_after": "a3_sola_tenant",
			"no_copy": 1,
			"description": (
				"The company sees only the Items in its own catalogue (Company Item) and sells from "
				"its own price list. Set for every tenant by provisioning."
			),
		},
		{
			"fieldname": "a3s_selling_price_list",
			"label": "Selling Price List",
			"fieldtype": "Link",
			"options": "Price List",
			"insert_after": "a3s_own_catalogue",
			"no_copy": 1,
			"depends_on": "a3s_own_catalogue",
			"description": "The company's own selling prices. Empty means the Selling Settings' list.",
		},
		{
			"fieldname": "a3s_catalogue_setup",
			"label": "Catalogue Setup",
			"fieldtype": "Select",
			"options": "\nPending\nDone",
			"insert_after": "a3s_selling_price_list",
			"no_copy": 1,
			"depends_on": "a3s_own_catalogue",
			"description": "Pending: the company's admin is asked the catalogue setup questions on sign-in.",
		},
		{
			"fieldname": "a3s_share_messages",
			"label": "Share Messages",
			"fieldtype": "Long Text",
			"insert_after": "a3s_catalogue_setup",
			"hidden": 1,
			"no_copy": 1,
			"description": "JSON: the company's own WhatsApp/email texts (Administration > Share messages).",
		},
	],
	"User": [
		{
			"fieldname": "a3_sola_tenant",
			"label": "Tenant",
			"fieldtype": "Link",
			"options": "Tenant",
			"read_only": 1,
			"insert_after": "user_type",
			"no_copy": 1,
			"description": (
				"The tenant this user belongs to. Empty means internal staff, who are not "
				"metered against any seat quota."
			),
		},
		{
			"fieldname": "a3_sola_active_company",
			"label": "Working In",
			"fieldtype": "Link",
			"options": "Company",
			"read_only": 1,
			"insert_after": "a3_sola_tenant",
			"no_copy": 1,
			"description": (
				"The company this login is working in now, for a login that works in several "
				"(Company Membership). Changed by the portal's company switcher."
			),
		},
	],
	# Who each customer, supplier, contact, address, campaign and letter head belongs to (api/party_company): ERPNext
	# shares them across companies, which let one tenant read another's clients.
	"Customer": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "customer_group",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company this record belongs to. Filled in when it is created.",
		}
	],
	"Supplier": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "supplier_group",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company this record belongs to. Filled in when it is created.",
		}
	],
	"Contact": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "company_name",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company this record belongs to. Filled in when it is created.",
		}
	],
	"Address": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "address_title",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company this record belongs to. Filled in when it is created.",
		}
	],
	"Campaign": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "campaign_name",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company this record belongs to. Filled in when it is created.",
		}
	],
	"Letter Head": [
		{
			"fieldname": "company",
			"label": "Company",
			"fieldtype": "Link",
			"options": "Company",
			"insert_after": "letter_head_name",
			"in_standard_filter": 1,
			"no_copy": 1,
			"description": "The company that prints on this letter head. Set when a company makes it its default.",
		}
	],
	# Global: offered to every client to copy into its own catalogue (api/catalogue,
	# Administration > Global Catalogue). Set in the desk by the platform team, on any company's
	# records; the copies are never Global themselves.
	**{
		doctype: [{
			"fieldname": "a3s_global",
			"label": "Global (offered to every company)",
			"fieldtype": "Check",
			"insert_after": after,
			"no_copy": 1,
			"allow_on_submit": 1 if doctype == "BOM" else 0,
			"description": (
				"Every company can import its own copy from Administration > Global Catalogue, whichever "
				"company this belongs to. Ticking a bundle, BOM or package ticks the items it is made of too."
			),
		}]
		for doctype, after in (("Item", "disabled"), ("Product Bundle", "disabled"), ("BOM", "is_default"),
			("Solar Package", "status"))
	},
}
