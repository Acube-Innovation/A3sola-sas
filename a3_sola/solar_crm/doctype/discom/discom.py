# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from a3_sola.api.uniqueness import assert_unique_in_company


class DISCOM(Document):
	def validate(self):
		# One record per board for the whole site: every company works with the same KSEB.
		# DISCOM carries no company, so this checks the name across the site.
		assert_unique_in_company(self, ["discom_name"])
