# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""One structure bill of materials of a roof type: the ERPNext BOM its mounting structure is
built from at a panel capacity. A job on that roof takes the one for its capacity, else the next
larger, else the largest (api/structure_bom.py)."""

from frappe.model.document import Document


class RoofTypeStructureBOM(Document):
	pass
