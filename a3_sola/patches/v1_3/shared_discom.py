# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""DISCOM and DISCOM Section are shared by every company.

Until now each company was seeded its own "KSEB" and its own sections, while A3 Sola
Settings' default DISCOM (a single, site-wide value) named only the first company's. A
second company's customer then started on the first company's DISCOM and was refused as a
cross-company link.

This folds the copies into one record per board: every DISCOM named KSEB or Kerala State
Electricity Board becomes one (the settings' default where it is one of them, otherwise the
one with the most sections), and any other board named twice becomes one too. A section
under a merged-away DISCOM is moved to the one kept, or, if that one already has the same
office (same name, in the same district or with no district on either), merged into it.
Every Link to a merged-away record is repointed, single settings included, and the copies
are deleted. The old company column is left in the tables and is no longer read.
"""

import frappe

KSEB_NAMES = ("kseb", "kerala state electricity board", "kerala state electricity board limited")


def execute():
	discoms = frappe.db.sql(
		"""select d.name, d.discom_name, d.creation, count(s.name) sections
		from `tabDISCOM` d left join `tabDISCOM Section` s on s.discom = d.name
		group by d.name""",
		as_dict=True,
	)
	if len(discoms) < 2:
		return

	default = frappe.db.get_single_value("A3 Sola Settings", "default_discom")
	groups = {}
	for d in discoms:
		key = (d.discom_name or "").strip().lower()
		groups.setdefault("kseb" if key in KSEB_NAMES else key, []).append(d)

	links = link_fields()
	for rows in groups.values():
		if len(rows) < 2:
			continue
		keep = next((r for r in rows if r.name == default), None) or sorted(
			rows, key=lambda r: (-r.sections, r.creation))[0]
		for row in rows:
			if row.name != keep.name:
				merge_discom(row.name, keep.name, links)


def link_fields():
	"""{target doctype: [(doctype, fieldname, is_single)]} for every Link to DISCOM or a section."""
	out = {"DISCOM": [], "DISCOM Section": []}
	rows = frappe.get_all(
		"DocField", filters={"fieldtype": "Link", "options": ["in", list(out)]}, fields=["parent", "fieldname", "options"]
	) + frappe.get_all(
		"Custom Field", filters={"fieldtype": "Link", "options": ["in", list(out)]}, fields=["dt as parent", "fieldname", "options"]
	)
	for row in rows:
		if not frappe.db.exists("DocType", row.parent):
			continue
		meta = frappe.get_meta(row.parent)
		if meta.is_virtual:
			continue
		if not meta.issingle and not frappe.db.has_column(row.parent, row.fieldname):
			continue
		entry = (row.parent, row.fieldname, bool(meta.issingle))
		if entry not in out[row.options]:
			out[row.options].append(entry)
	return out


def repoint(target, old, new, links):
	for doctype, fieldname, is_single in links[target]:
		if is_single:
			frappe.db.sql(
				"update `tabSingles` set value=%s where doctype=%s and field=%s and value=%s",
				(new, doctype, fieldname, old),
			)
		else:
			frappe.db.sql(f"update `tab{doctype}` set `{fieldname}`=%s where `{fieldname}`=%s", (new, old))


def _norm(value):
	return (value or "").strip().lower()


def merge_discom(old, new, links):
	kept = frappe.get_all("DISCOM Section", filters={"discom": new},
		fields=["name", "section_name", "district", "section_code"])
	by_name = {}
	for s in kept:
		by_name.setdefault(_norm(s.section_name), []).append(s)

	for s in frappe.get_all("DISCOM Section", filters={"discom": old},
			fields=["name", "section_name", "district", "section_code"]):
		same = [k for k in by_name.get(_norm(s.section_name), [])
			if not k.district or not s.district or _norm(k.district) == _norm(s.district)]
		if same:
			target = same[0]
			if not target.section_code and s.section_code:
				frappe.db.set_value("DISCOM Section", target.name, "section_code", s.section_code, update_modified=False)
			if not target.district and s.district:
				frappe.db.set_value("DISCOM Section", target.name, "district", s.district, update_modified=False)
			repoint("DISCOM Section", s.name, target.name, links)
			frappe.db.delete("DISCOM Section", {"name": s.name})
		else:
			frappe.db.set_value("DISCOM Section", s.name, "discom", new, update_modified=False)
			by_name.setdefault(_norm(s.section_name), []).append(s)

	repoint("DISCOM", old, new, links)
	frappe.db.delete("DISCOM", {"name": old})
