# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The customer documents attached but never read - a KSEB bill, an Aadhaar card, a passbook or
cheque on a lead or a customer - are read in the background, so the subsidy eligibility check
shows what they say (api/document_evidence.read_later). Read only when someone pressed Read
until now."""

import frappe

from a3_sola.api import document_evidence
from a3_sola.api.portal_attachments import READERS


def execute():
	for doctype in document_evidence.DOCTYPES:
		readable = [t for (dt, t) in READERS if dt == doctype]
		files = frappe.get_all("File", filters={"attached_to_doctype": doctype, "attached_to_name": ["is", "set"], "is_folder": 0,
			"a3s_document_type": ["in", readable], document_evidence.READ_ON: ["is", "not set"]}, pluck="name")
		document_evidence.read_later(files)
