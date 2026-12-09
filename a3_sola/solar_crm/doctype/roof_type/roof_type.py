# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from a3_sola.api.catalogue import bom_usable
from a3_sola.api.uniqueness import assert_unique_in_company


class RoofType(Document):
	def validate(self):
		# Per company, not globally: every tenant needs its own copy of this master.
		assert_unique_in_company(self, ['roof_type'])
		self.validate_structure_boms()

	def validate_structure_boms(self):
		"""Each structure BOM a submitted, active BOM the roof's company may use, for a capacity above
		0 that no other row has; the rows kept in capacity order."""
		seen = set()
		for row in self.get("structure_boms") or []:
			kw = flt(row.panel_capacity_kw, 2)
			if kw <= 0:
				frappe.throw(_("Row {0} of Structure BOMs: give the panel capacity in kW.").format(row.idx),
					title=_("Missing Capacity"))
			if kw in seen:
				frappe.throw(_("Structure BOMs: {0} kW is listed twice. Keep one BOM for each capacity.").format(
					frappe.format(kw, {"fieldtype": "Float"})), title=_("Capacity Listed Twice"))
			seen.add(kw)
			bom = frappe.db.get_value("BOM", row.bom, ["docstatus", "is_active", "company"], as_dict=True) if row.bom else None
			if not bom:
				frappe.throw(_("Row {0} of Structure BOMs: choose a BOM.").format(row.idx), title=_("Missing BOM"))
			if bom.docstatus != 1 or not bom.is_active:
				frappe.throw(_("BOM {0} is not submitted and active, so a job cannot use it.").format(frappe.bold(row.bom)),
					title=_("BOM Not Ready"))
			if self.company and not bom_usable(bom.company, self.company):
				frappe.throw(_("BOM {0} belongs to {1}, not {2}.").format(frappe.bold(row.bom), bom.company, self.company),
					title=_("Another Company's BOM"))
		rows = sorted(self.get("structure_boms") or [], key=lambda r: flt(r.panel_capacity_kw))
		for i, row in enumerate(rows, 1):
			row.idx = i
		self.set("structure_boms", rows)
