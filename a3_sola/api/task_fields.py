# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The details a task's documents print that are still empty, asked for as the task is completed.

Read off the job's own document templates for the task (the `consumer.x` and `installation.x`
each body prints), so a template that starts printing a field asks for it with no list to keep.
Never a gate: the task completes without them, and the documents print a blank there.
"""

import re

import frappe
from frappe import _

#: A template's variable, and the record it reads.
SOURCES = {"consumer": "Solar Consumer", "installation": "Solar Installation"}
#: `task` and `source` are the task's own document, whose form asks for its fields itself.
REFERENCE = re.compile(r"\b(consumer|installation|task|source)\.(\w+)")
# shortcut: Link and table fields are not asked for (the popup has plain inputs only); add a
# picker when a document's missing Link (a DISCOM section, say) has to be filled from here.
FILLABLE = ("Data", "Int", "Float", "Currency", "Date", "Select", "Small Text")


def _job(installation=None, task_code=None, slug=None, name=None):
	"""The job and task asked about: named, or those of a task's document (`slug`, `name`)."""
	if slug and name:
		from a3_sola.api.tasks import code_for
		from a3_sola.www.a3solaportal.collections import get_collection

		doc = frappe.get_doc(get_collection(slug)["doctype"], name)
		installation, task_code = doc.get("solar_installation"), code_for(doc)
	if not (installation and task_code):
		return None, None
	inst = frappe.get_doc("Solar Installation", installation)
	inst.check_permission("read")
	return inst, task_code


def _references(inst, task_code):
	"""(variable, fieldname, document name) for each field the task's document templates print."""
	documents = {}
	for d in inst.documents:
		if d.stage_code == task_code and d.solar_document_template:
			documents.setdefault(d.solar_document_template, d.document_name)
	if not documents:
		return []
	return [(variable, fieldname, documents[template.name])
		for template in frappe.get_all("Solar Document Template", filters={"name": ("in", list(documents))},
			fields=["name", "body_template"], order_by="name")
		for variable, fieldname in sorted(set(REFERENCE.findall(template.body_template or "")))]


def _missing(inst, task_code):
	"""Each empty field the task's documents print, with its record and the documents it prints on.
	Only what the user may fill: a plain, editable field of a record they may edit."""
	records = {"installation": inst}
	if inst.solar_consumer:
		records["consumer"] = frappe.get_doc("Solar Consumer", inst.solar_consumer)
	found = {}
	for variable, fieldname, document in _references(inst, task_code):
		doc = records.get(variable)
		df = doc and doc.meta.get_field(fieldname)
		if not df or df.fieldtype not in FILLABLE or df.read_only or df.hidden or df.fetch_from:
			continue
		if doc.get(fieldname) or not doc.has_permission("write"):
			continue
		entry = found.setdefault((variable, fieldname), {
			"doc": doc, "doctype": doc.doctype, "fieldname": fieldname, "label": _(df.label),
			"fieldtype": df.fieldtype, "documents": [],
			"options": [o for o in (df.options or "").split("\n") if o] if df.fieldtype == "Select" else [],
		})
		if document not in entry["documents"]:
			entry["documents"].append(document)
	return list(found.values())


@frappe.whitelist()
def missing(installation=None, task_code=None, slug=None, name=None):
	"""What to ask for before the task is completed: `fields`, the customer's and the job's empty
	details its documents print; and `printed`, the documents each field of the task's own form
	prints on, for the form to say what an empty one leaves blank."""
	inst, task_code = _job(installation, task_code, slug, name)
	if not inst:
		return {"fields": [], "printed": {}}
	printed = {}
	for variable, fieldname, document in _references(inst, task_code):
		if variable in ("task", "source") and document not in printed.setdefault(fieldname, []):
			printed[fieldname].append(document)
	return {"fields": [{k: v for k, v in f.items() if k != "doc"} for f in _missing(inst, task_code)], "printed": printed}


@frappe.whitelist(methods=["POST"])
def fill(values, installation=None, task_code=None, slug=None, name=None):
	"""Save what the popup was given - only fields it asked for, on records the user may edit."""
	inst, task_code = _job(installation, task_code, slug, name)
	if not inst:
		frappe.throw(_("Which task?"))
	asked = {(f["doctype"], f["fieldname"]): f["doc"] for f in _missing(inst, task_code)}
	changed = {}
	for item in frappe.parse_json(values) or []:
		doc = asked.get((item.get("doctype"), item.get("fieldname")))
		if not doc:
			frappe.throw(_("{0} is not asked for on this task.").format(item.get("fieldname")))
		doc.set(item["fieldname"], item.get("value"))
		changed[doc.doctype] = doc
	for doc in changed.values():
		doc.save()
	return len(changed)
