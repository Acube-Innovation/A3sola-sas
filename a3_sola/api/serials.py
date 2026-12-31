# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Serial traceability - a compliance requirement, not bookkeeping.

The ministry rejects national-portal submissions containing repeated module or inverter
serial numbers, and NISE operates a DCR verification portal tracing cells to modules by
serial. Serials must flow Purchase Receipt -> Delivery Note -> one and only one
installation, with a hard uniqueness guard and a manifest export.
"""

import csv
import io

import re

import frappe
from frappe import _
from frappe.utils import cint, flt

from a3_sola.api.settings import get_value
from a3_sola.solar_crm.doctype.solar_package.solar_package import default_module


def validate_serial_uniqueness(serial_no, installation, company=None):
	"""Raise if this serial is already consumed by another installation."""
	if not get_value("enforce_serial_uniqueness"):
		return
	filters = {
		"serial_no": serial_no,
		"parenttype": "Solar Installation",
		"parent": ["!=", installation],
	}
	rows = frappe.get_all("Installation Serial Register", filters=filters, fields=["parent"], limit=1)
	if not rows:
		return
	other = rows[0].parent
	if company and frappe.db.get_value("Solar Installation", other, "company") != company:
		# Still a duplicate on the portal, but name it precisely.
		pass
	frappe.throw(
		_("Serial {0} is already recorded on installation {1}. The national portal rejects "
		  "submissions containing a repeated serial.").format(
			frappe.bold(serial_no), frappe.utils.get_link_to_form("Solar Installation", other)
		),
		title=_("Duplicate Serial"),
	)


def expected_modules(inst):
	"""Modules the job carries: the estimate's panel rows first (what was sold), else the package's."""
	panels = sum(int(r.get("nos") or r.get("panel_count") or 0)
		for r in inst.get("panels") or [] if not r.get("is_option"))
	return panels or int(inst.get("modules_expected") or inst.get("module_count") or 0)


def validate_register(installation):
	"""Guard uniqueness within the document and across installations, then roll counts."""
	seen = set()
	modules = inverters = 0
	for row in installation.serials:
		if not row.serial_no:
			continue
		key = row.serial_no.strip().upper()
		if key in seen:
			frappe.throw(
				_("Serial {0} appears twice on this installation.").format(frappe.bold(row.serial_no)),
				title=_("Duplicate Serial"),
			)
		seen.add(key)
		validate_serial_uniqueness(row.serial_no, installation.name, installation.company)
		if row.component_type == "Module":
			modules += 1
		elif row.component_type == "Inverter":
			inverters += 1

	expected = 0
	if installation.solar_package:
		# The count now lives on the package's default module option, not on the package.
		module = default_module(installation.solar_package)
		expected = flt(module.module_count) if module else 0
	installation.modules_expected = expected_modules(installation) or int(expected or 0)
	installation.modules_captured = modules
	installation.inverters_captured = inverters
	installation.serial_capture_complete = (
		1 if installation.modules_expected and modules >= installation.modules_expected and inverters else 0
	)


@frappe.whitelist()
def pull_serials_from_delivery_note(installation):
	"""Import every serialised item from Delivery Notes linked to this installation."""
	doc = frappe.get_doc("Solar Installation", installation)
	doc.check_permission("write")

	notes = frappe.get_all(
		"Delivery Note",
		filters={"solar_installation": doc.name, "docstatus": 1},
		pluck="name",
	)
	if not notes and doc.sales_order:
		notes = frappe.get_all(
			"Delivery Note Item",
			filters={"against_sales_order": doc.sales_order, "docstatus": 1},
			pluck="parent",
			distinct=True,
		)

	existing = {r.serial_no for r in doc.serials if r.serial_no}
	added = 0
	for note in notes:
		for item in frappe.get_all(
			"Delivery Note Item",
			filters={"parent": note},
			fields=["item_code", "serial_no"],
		):
			for serial in (item.serial_no or "").split("\n"):
				serial = serial.strip()
				if not serial or serial in existing:
					continue
				doc.append("serials", _serial_row(serial, item.item_code, note))
				existing.add(serial)
				added += 1

	if added:
		doc.flags.ignore_validate_update_after_submit = True
		doc.save(ignore_permissions=True)
	return {"added": added, "delivery_notes": notes}


def _serial_row(serial, item_code, delivery_note):
	item = frappe.db.get_value(
		"Item", item_code, ["item_name", "is_dcr", "dcr_certificate_no", "item_group"], as_dict=True
	) or frappe._dict()
	detail = frappe.db.get_value(
		"Serial No", serial, ["item_code", "purchase_document_no"], as_dict=True
	) or frappe._dict()
	component = "Module" if "module" in (item.item_name or "").lower() or "panel" in (item.item_name or "").lower() else (
		"Inverter" if "inverter" in (item.item_name or "").lower() else "Other"
	)
	return {
		"component_type": component,
		"serial_no": serial,
		"item": item_code,
		"model_number": item.item_name,
		"dcr_certificate_no": item.dcr_certificate_no,
		"delivery_note": delivery_note,
		"purchase_receipt": detail.purchase_document_no,
	}


@frappe.whitelist()
def export_serial_manifest(installation):
	"""CSV in the format chosen in Settings, for portal submission and DCR audit."""
	doc = frappe.get_doc("Solar Installation", installation)
	doc.check_permission("read")

	columns = [
		"Installation", "Consumer Number", "DISCOM", "Capacity kW", "Component Type",
		"Manufacturer", "Model", "Serial Number", "Wattage", "DCR Certificate", "Installation Date",
	]
	buffer = io.StringIO()
	writer = csv.writer(buffer)
	writer.writerow(columns)
	discom = frappe.db.get_value("DISCOM", doc.discom, "discom_name") if doc.discom else ""
	for row in doc.serials:
		writer.writerow(
			[
				doc.name, doc.consumer_number, discom, doc.capacity_kw, row.component_type,
				row.manufacturer, row.model_number, row.serial_no, row.wattage,
				row.dcr_certificate_no, doc.warranty_start_date or "",
			]
		)

	frappe.response["filename"] = f"serial-manifest-{doc.name}.csv"
	frappe.response["filecontent"] = buffer.getvalue()
	frappe.response["type"] = "binary"
	return buffer.getvalue()


@frappe.whitelist()
def get_completion_report_data(installation):
	"""The exact field set the bank and DISCOM completion reports carry.

	Both document templates render from this one function, so the two completion reports
	cannot disagree with each other or with the serial register.
	"""
	doc = frappe.get_doc("Solar Installation", installation)
	doc.check_permission("read")
	consumer = frappe.get_doc("Solar Consumer", doc.solar_consumer)
	section_id = doc.discom_section or consumer.get("discom_section") or doc.get("consumer_discom_section")
	section = frappe.db.get_value("DISCOM Section", section_id, "section_name") if section_id else ""
	# Else the section a paper on the job already names (agreement, net metering, commissioning).
	for doctype in () if section else ("Solar Agreement", "Net Metering Agreement", "Commissioning Report"):
		section = frappe.db.get_value(doctype, {"solar_installation": doc.name, "docstatus": ["<", 2],
			"electrical_section": ["is", "set"]}, "electrical_section", order_by="creation desc") or section
	# The project page reads the estimate's panel and inverter rows; the flat fields can be stale.
	# Only the quoted rows: the rows that are options are the alternatives not chosen.
	panels = [r for r in doc.panels if not r.get("is_option")] or list(doc.panels)
	inverters_quoted = [r for r in doc.inverters if not r.get("is_option")] or list(doc.inverters)
	panel = panels[0] if panels else None
	inverter = inverters_quoted[0] if inverters_quoted else None
	# The plant's size is the selected package's, as the proposal quotes it.
	package_kw = flt(frappe.db.get_value("Solar Package", doc.solar_package, "capacity_kw")) if doc.get("solar_package") else 0
	plant_kw = package_kw or flt(doc.capacity_kw)
	module_make = (panel.panel_make if panel else None) or doc.module_make
	module_wp = flt(panel.panel_capacity_wp if panel else 0) or flt(doc.module_wattage)
	inverter_make = (inverter.inverter_make if inverter else None) or doc.inverter_make
	# The inverter's rated kW as the package names it ("Solinteg 3 kW 1PH ..."), not the model's
	# exact rating (3.3), which the row's capacity field holds.
	def named_kw(row):
		found = re.search(r"(\d+(?:\.\d+)?)\s*kw\b", row.get("specification") or "", re.I)
		return flt(found.group(1)) if found else flt(row.inverter_capacity_kw)

	inverter_kw = flt(sum(flt(r.nos or r.inverter_count or 1) * named_kw(r) for r in inverters_quoted)) or flt(doc.inverter_capacity_kw)

	# Several units print as each one's rating and how many ("1KW x 3Nos"), not their total.
	units = {}
	for r in inverters_quoted:
		units[named_kw(r)] = units.get(named_kw(r), 0) + cint(r.nos or r.inverter_count or 1)
	inverter_rating = " + ".join(f"{kw:g}KW x {nos}Nos" if nos > 1 else f"{kw:g}KW"
		for kw, nos in units.items() if kw) or f"{inverter_kw:g}KW"

	modules = [r for r in doc.serials if r.component_type == "Module"]
	inverters = [r for r in doc.serials if r.component_type == "Inverter" and not r.serial_no.upper().startswith("DTU")]

	return {
		"consumer_name": consumer.consumer_name,
		# The installation site as typed on the customer, else its Address record's first line.
		"address": (consumer.get("installation_site_address") or (
			frappe.db.get_value("Address", consumer.installation_address, "address_line1")
			if consumer.installation_address else ""
		)).replace("<br>", ", "),
		"consumer_number": consumer.consumer_number,
		"electrical_section": section,
		"service_connection_type": consumer.connection_type,
		"plant_capacity": f"{plant_kw:g} kW {doc.system_type or ''}".strip(),
		"module_make_and_wattage": (
			f"{frappe.db.get_value('Component Make', module_make, 'make_name') or ''} "
			f"{module_wp:g}Wp"
		).strip(),
		"module_serial_numbers": [r.serial_no for r in modules],
		"module_count": len(modules),
		"inverter_make_and_capacity": (
			f"{frappe.db.get_value('Component Make', inverter_make, 'make_name') or ''} "
			f"{inverter_rating} {doc.system_type or ''}"
		).strip(),
		"inverter_serial_number": inverters[0].serial_no if inverters else "",
		# The parts, for a sheet that lays them out its own way (Data for Completion Report).
		"capacity_kw": plant_kw,
		"system_type": doc.system_type or "",
		"module_make": frappe.db.get_value("Component Make", module_make, "make_name") or "",
		"module_wattage": module_wp,
		"inverter_make": frappe.db.get_value("Component Make", inverter_make, "make_name") or "",
		"inverter_capacity_kw": inverter_kw,
		"inverter_rating": inverter_rating,
		"inverter_serial_numbers": [r.serial_no for r in inverters],
	}
