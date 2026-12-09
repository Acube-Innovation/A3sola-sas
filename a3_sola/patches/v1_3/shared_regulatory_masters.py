# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The tariff, the statutory fee schedule, the subsidy schemes and the grid regulation rules
are shared by every company, as the DISCOM already is (patches/v1_3/shared_discom).

The regulator, the DISCOM or the government sets them, not the installer, yet each company
was seeded its own "KSEB Domestic Bimonthly", "KSEB 2026-27", "PM Surya Ghar" and KSERC rule.
Once the DISCOM became one record for everyone, a lookup by DISCOM (the estimate's tariff,
say) found whichever company's copy was touched last, and a second company's proposal was
refused as a cross-company link.

This folds the copies into one record per title: the one A3 Sola Settings names as its
default where it is one of them, otherwise the oldest. Every Link to a merged-away copy is
repointed, single settings included, and the copies and their child rows are deleted. The old
company column is left in the tables and is no longer read.
"""

import frappe

#: doctype: (title field, A3 Sola Settings default field or None)
MASTERS = {
	"Electricity Tariff": ("tariff_name", "default_tariff"),
	"Statutory Fee Schedule": ("schedule_name", "default_fee_schedule"),
	"Subsidy Scheme": ("scheme_name", "default_subsidy_scheme"),
	"Grid Regulation Rule": ("rule_code", None),
}


def execute():
	for doctype, (title_field, setting) in MASTERS.items():
		if not frappe.db.table_exists(doctype):
			continue
		merge_copies(doctype, title_field, setting)


def merge_copies(doctype, title_field, setting):
	rows = frappe.db.sql(
		f"select name, `{title_field}` title, creation from `tab{doctype}` order by creation, name",
		as_dict=True,
	)
	groups = {}
	for row in rows:
		groups.setdefault((row.title or "").strip().lower(), []).append(row)

	default = frappe.db.get_single_value("A3 Sola Settings", setting) if setting else None
	links = None
	for key, copies in groups.items():
		if not key or len(copies) < 2:
			continue
		keep = next((r for r in copies if r.name == default), None) or copies[0]
		links = links if links is not None else link_fields(doctype)
		for row in copies:
			if row.name != keep.name:
				repoint(links, row.name, keep.name)
				delete_record(doctype, row.name)


def link_fields(target):
	"""[(doctype, fieldname, is_single)] for every Link to `target`, custom fields included."""
	rows = frappe.get_all(
		"DocField", filters={"fieldtype": "Link", "options": target}, fields=["parent", "fieldname"]
	) + frappe.get_all(
		"Custom Field", filters={"fieldtype": "Link", "options": target}, fields=["dt as parent", "fieldname"]
	)
	out = []
	for row in rows:
		if not frappe.db.exists("DocType", row.parent):
			continue
		meta = frappe.get_meta(row.parent)
		if meta.is_virtual:
			continue
		if not meta.issingle and not frappe.db.has_column(row.parent, row.fieldname):
			continue
		entry = (row.parent, row.fieldname, bool(meta.issingle))
		if entry not in out:
			out.append(entry)
	return out


def repoint(links, old, new):
	for doctype, fieldname, is_single in links:
		if is_single:
			frappe.db.sql(
				"update `tabSingles` set value=%s where doctype=%s and field=%s and value=%s",
				(new, doctype, fieldname, old),
			)
		else:
			frappe.db.sql(f"update `tab{doctype}` set `{fieldname}`=%s where `{fieldname}`=%s", (new, old))


def delete_record(doctype, name):
	"""The copy and its child rows, without the link checks a delete_doc would make: every
	link to it has just been repointed."""
	for df in frappe.get_meta(doctype).get_table_fields():
		frappe.db.delete(df.options, {"parent": name, "parenttype": doctype})
	frappe.db.delete(doctype, {"name": name})
