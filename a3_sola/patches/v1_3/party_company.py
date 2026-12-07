# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Customers, suppliers, contacts and addresses get the company they belong to.

ERPNext shares them across companies, so every tenant could list every other tenant's
clients. The field is created here rather than left to after_migrate, because the existing
records have to be stamped in this same run: the permission layer hides an unstamped one
from every tenant (api/party_company).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api import party_company
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS


def execute():
	create_custom_fields(
		{doctype: PLATFORM_CUSTOM_FIELDS[doctype] for doctype in party_company.PARTY_DOCTYPES},
		ignore_validate=True,
	)
	for doctype in party_company.PARTY_DOCTYPES:
		frappe.clear_cache(doctype=doctype)
	party_company.backfill()
