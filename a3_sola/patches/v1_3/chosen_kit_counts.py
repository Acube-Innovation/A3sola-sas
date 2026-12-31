"""Jobs took their module count, make and wattage from every panel row of the estimate,
options included (6 panels sold showed as 17). Put the chosen rows' values back."""

import frappe
from frappe.utils import cint, flt


COPIED = ("module_count", "module_make", "module_wattage", "inverter_make", "inverter_capacity_kw")


def execute():
	names = frappe.get_all("Design Estimate Panel",
		filters={"parenttype": "Solar Installation", "is_option": 1}, pluck="parent", distinct=True)
	names += frappe.get_all("Design Estimate Inverter",
		filters={"parenttype": "Solar Installation", "is_option": 1}, pluck="parent", distinct=True)
	for name in set(names):
		fix(frappe.get_doc("Solar Installation", name))


def fix(job):
	values = {}

	def correct(field, wrong, right):
		# Only a value still holding what the bug wrote: one typed since stays.
		if right and wrong != right and job.get(field) == wrong:
			values[field] = right

	panels = [r for r in job.panels if not r.is_option]
	if panels:
		total = sum(cint(r.nos) for r in job.panels)
		chosen = sum(cint(r.nos) for r in panels)
		correct("module_count", total, chosen)
		correct("module_make", job.panels[0].panel_make, panels[0].panel_make)
		correct("module_wattage", flt(job.panels[0].panel_capacity_wp), flt(panels[0].panel_capacity_wp))
		# Always worked out, never typed.
		if chosen and job.modules_expected != chosen:
			values["modules_expected"] = chosen
			values["serial_capture_complete"] = cint(cint(job.modules_captured) >= chosen and cint(job.inverters_captured) > 0)
	inverters = [r for r in job.inverters if not r.is_option]
	if inverters:
		correct("inverter_make", job.inverters[0].inverter_make, inverters[0].inverter_make)
		correct("inverter_capacity_kw", flt(job.inverters[0].inverter_capacity_kw), flt(inverters[0].inverter_capacity_kw))
	if not values:
		return
	frappe.db.set_value("Solar Installation", job.name, values, update_modified=False)
	fix_draft_reports(job, values)


def fix_draft_reports(job, values):
	"""Draft Commissioning Reports copied the job's values; a make is held there by its name."""
	for report in frappe.get_all("Commissioning Report",
			filters={"solar_installation": job.name, "docstatus": 0}, fields=["name", *COPIED]):
		changed = {}
		for field in COPIED:
			if field not in values:
				continue
			wrong, right = job.get(field), values[field]
			if field.endswith("_make"):
				wrong, right = (frappe.db.get_value("Component Make", m, "make_name") for m in (wrong, right))
			if report[field] == wrong:
				changed[field] = right
		if changed:
			frappe.db.set_value("Commissioning Report", report.name, changed, update_modified=False)
