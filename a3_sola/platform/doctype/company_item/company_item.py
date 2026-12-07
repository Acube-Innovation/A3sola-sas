# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class CompanyItem(Document):
	def validate(self):
		if frappe.db.exists("Company Item", {"company": self.company, "item": self.item, "name": ["!=", self.name]}):
			frappe.throw(_("{0} is already in {1}'s catalogue.").format(self.item, self.company), frappe.DuplicateEntryError)
