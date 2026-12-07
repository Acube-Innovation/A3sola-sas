# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Campaigns and letter heads get the company they belong to.

ERPNext shares both across companies, so a new tenant could list another company's
campaigns and letter heads. The field is created here, not left to after_migrate, because
the existing records are stamped in this same run: the permission layer hides an unstamped
one from every tenant (api/party_company). A letter head goes to the company that prints on
it by default; a campaign to the company whose leads came from it; else the site's company.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api import party_company
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS

DOCTYPES = ("Campaign", "Letter Head")


def execute():
	create_custom_fields({doctype: PLATFORM_CUSTOM_FIELDS[doctype] for doctype in DOCTYPES}, ignore_validate=True)
	for doctype in DOCTYPES:
		frappe.clear_cache(doctype=doctype)
	party_company.backfill()
