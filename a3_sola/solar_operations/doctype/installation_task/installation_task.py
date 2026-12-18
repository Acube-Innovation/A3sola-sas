# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A task of an installation that has no document of its own.

Form 1 generation, the advance, the design freeze, a contractor's certificate, a meter
purchase: each is a status, an assignee, a date, what it cost, and the evidence it produced
or received. One doctype carries all of them; the task code decides which section shows.

Completing the task is a two-step act on purpose - status Completed, then submit - because
the installation's task row flips only on submit, and a task somebody is still filling in
must not read as done to everyone else.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, today

from a3_sola.api import documents
from a3_sola.api.naming import set_name
from a3_sola.api.permissions import assert_same_company

LINKS = (
	("solar_installation", "Solar Installation"),
	("solar_consumer", "Solar Consumer"),
	("solar_contractor", "Solar Contractor"),
)

#: What each task must show before it may be called Completed. A field name, or a callable
#: that takes the document and returns a missing-item message or None.
REQUIRED_EVIDENCE = {
	"ADV": ("amount", "paid_on"),
	"BAL": ("amount", "paid_on"),
	"PORTUPD": ("dcr_certificate",),
	"KTST": ("result", "signed_checklist"),
	"MTR": ("meter_serial",),
	"DSGN": ("bom",),
}

#: Documents a task can generate for itself, by task code.
TASK_DOCUMENTS = {"FRM1": ["KSEB-FORM-1"], "DSGN": ["BOM-SUMMARY"]}

LABELS = {
	"amount": "Amount", "paid_on": "Paid On", "certificate": "Certificate",
	"certificate_no": "Certificate No", "dcr_certificate": "DCR Certificate", "result": "Result",
	"signed_checklist": "Signed Checklist", "meter_serial": "Meter Serial No", "bom": "Bill of Materials",
}


class InstallationTask(Document):
	def autoname(self):
		set_name(self, "installation_task_series_prefix", ".YYYY.-.#####", fallback="SOL-TSK")

	def validate(self):
		self.pull_installation()
		assert_same_company(self, LINKS)
		self.validate_task_code()
		self.validate_one_open()
		self.set_defaults()
		self.stamp_uploads()
		self.take_pending()

	def take_pending(self):
		"""What the supplier could not give. A row's Pending Qty - between nothing and the row's
		own quantity - moves that much off the list into Pending Items, to be sent to the next
		supplier; it comes back when ticked Received (api/purchase_list)."""
		from a3_sola.api.purchase_list import move_to_pending
		from a3_sola.api.structure_bom import MATERIAL_LISTS

		if self.task_code not in MATERIAL_LISTS:
			return
		for row in self.get(MATERIAL_LISTS[self.task_code][0]) or []:
			if flt(row.pending_qty) < 0:
				row.pending_qty = 0
			if flt(row.pending_qty) > flt(row.qty):
				frappe.throw(_("Row {0} ({1}): the pending quantity {2:g} is more than the {3:g} on the list.").format(
					row.idx, row.material, flt(row.pending_qty), flt(row.qty)), title=_("Pending Quantity"))
		move_to_pending(self)

	def require_nothing_pending(self):
		from a3_sola.api.purchase_list import pending_rows
		from a3_sola.api.structure_bom import MATERIAL_LISTS

		pending = pending_rows(self) if self.task_code in MATERIAL_LISTS else []
		if pending:
			names = ", ".join(r.material for r in pending[:5]) + (_(" and {0} more").format(len(pending) - 5) if len(pending) > 5 else "")
			frappe.throw(_("{0} item(s) are still pending: {1}. Tick them Received when they arrive, before completing the task.").format(
				len(pending), names), title=_("Items Still Pending"))

	def pull_installation(self):
		"""The company is the installation's, never the session default."""
		installation = frappe.get_cached_doc("Solar Installation", self.solar_installation)
		self.company = installation.company
		if not self.task_name and self.task_code and self.task_code != "OTHER":
			row = next((r for r in installation.stages if r.stage_code == self.task_code), None)
			self.task_name = row.stage_name if row else self.task_code

	def validate_task_code(self):
		"""The code must be one of this installation's tasks that runs in an Installation Task."""
		if self.task_code == "OTHER":
			if not self.task_name:
				frappe.throw(_("Give an ad-hoc task a name."))
			return
		installation = frappe.get_cached_doc("Solar Installation", self.solar_installation)
		row = next((r for r in installation.stages if r.stage_code == self.task_code), None)
		if not row:
			frappe.throw(
				_("Task {0} is not on installation {1}.").format(self.task_code, self.solar_installation)
			)
		if row.task_doctype and row.task_doctype != self.doctype:
			frappe.throw(
				_("Task {0} is carried out in a {1}, not here.").format(self.task_code, _(row.task_doctype)),
				title=_("Wrong Document"),
			)

	def validate_one_open(self):
		if self.task_code == "OTHER":
			return
		other = frappe.db.get_value(
			"Installation Task",
			{
				"solar_installation": self.solar_installation,
				"task_code": self.task_code,
				"docstatus": 0,
				"name": ["!=", self.name],
			},
			"name",
		)
		if other:
			frappe.throw(
				_("Task {0} already has an open document, {1}. Finish or delete that one.").format(
					self.task_code, frappe.utils.get_link_to_form("Installation Task", other)
				)
			)

	def set_defaults(self):
		if not self.assigned_by:
			self.assigned_by = frappe.session.user
		if not self.assigned_on:
			self.assigned_on = today()
		if self.status == "In Progress" and not self.started_on:
			self.started_on = today()
		if self.status == "Completed" and not self.completed_on:
			self.completed_on = today()
		if self.task_code == "MTR" and flt(self.meter_cost) and not flt(self.cost):
			self.cost = self.meter_cost
			self.cost_category = self.cost_category or "Material"
		if self.task_code in ("SPROC", "PROC"):
			self.set_delivery()
		if self.task_code == "SPROC":
			self.pull_structure()
		if self.task_code == "SPROC" and self.status == "Completed" and not self.structure_procured_on:
			self.structure_procured_on = self.completed_on or today()
		if self.task_code == "PROC":
			self.pull_material()
		if self.task_code == "PROC" and self.status == "Completed" and not self.materials_procured_on:
			self.materials_procured_on = self.completed_on or today()

	def set_delivery(self):
		"""Who is billed and where the material goes, by the delivery method (api/material_delivery)."""
		from a3_sola.api import material_delivery

		self.delivery_method = self.delivery_method or material_delivery.VENDOR
		self.bill_to, self.ship_to = material_delivery.blocks(self)

	def on_update(self):
		self.sync_dispatch()
		self.share_jan_samarth_id()
		# Form 1's submission date starts its month of validity (api/form_validity).
		from a3_sola.api.form_validity import refresh_from_task

		refresh_from_task(self)

	def on_cancel(self):
		self.sync_dispatch()

	def share_jan_samarth_id(self):
		"""The Jan Samarth task's reference is the job's Jan Samarth ID: on the job, and on its loan
		applications that do not have one yet (a value typed there is never replaced)."""
		reference = (self.get("approval_reference") or "").strip()
		if self.task_code != "DAL" or not reference or not self.solar_installation:
			return
		share_jan_samarth_id(self.solar_installation, reference)

	def sync_dispatch(self):
		"""Material Dispatch follows the procurement tasks' delivery methods."""
		if self.task_code in ("SPROC", "PROC") and self.solar_installation:
			from a3_sola.api import material_delivery

			material_delivery.sync_dispatch(self.solar_installation)

	def pull_material(self):
		"""The project's bill of materials - frozen in its Design Freeze, else its package's -
		unless one was chosen here, and its lines."""
		from a3_sola.api import structure_bom

		if not self.material_bom:
			self.material_bom = structure_bom.material_bom_for(self.solar_installation)
		if not self.get("materials") and self.material_bom:
			structure_bom.fill_materials(self)
		structure_bom.match_items(self.get("materials") or [])

	def pull_structure(self):
		"""The project's roof type and capacity, and its structure BOM - frozen in its Design
		Freeze, else the package's - unless one was chosen here."""
		from a3_sola.api import structure_bom

		inst = frappe.get_doc("Solar Installation", self.solar_installation)
		self.structure_roof_type = inst.roof_type
		self.structure_capacity_kw = inst.capacity_kw
		if not self.structure_bom:
			self.structure_bom = structure_bom.bom_for(inst)
		if not self.get("structure_materials") and self.structure_bom:
			structure_bom.fill_materials(self)
		structure_bom.match_items(self.get("structure_materials") or [])

	def stamp_uploads(self):
		for row in self.uploads or []:
			if not row.uploaded_by:
				row.uploaded_by = frappe.session.user
				row.uploaded_on = frappe.utils.now_datetime()

	def require_evidence(self):
		missing = [
			LABELS.get(field, field)
			for field in REQUIRED_EVIDENCE.get(self.task_code, ())
			if not self.get(field)
		]
		if self.task_code == "DAL" and not approval_letters(self):
			missing.append(_("the digital approval letter (attach it under Attachments as Digital Approval Letter)"))
		if missing:
			frappe.throw(
				_("Task {0} cannot be completed without: {1}").format(self.task_code, ", ".join(missing)),
				title=_("Evidence Required"),
			)

	def before_submit(self):
		"""What the record needs to be submitted. Its task completes without it, the record then
		staying a draft (api/tasks.complete_from_page)."""
		if self.status not in ("Completed", "Skipped"):
			frappe.throw(
				_("Set the status to Completed (or Skipped, with a reason) before submitting."),
				title=_("Not Finished"),
			)
		if self.status == "Completed":
			self.require_nothing_pending()
			self.require_evidence()

	def on_submit(self):
		"""A bank-funded advance or balance settles the lender's milestone on the plan."""
		if self.task_code not in ("ADV", "BAL") or self.status != "Completed":
			return
		if self.payer != "Bank" or not flt(self.amount):
			return
		try:
			from a3_sola.api import billing

			billing.on_loan_disbursed(
				self.solar_installation, "Advance" if self.task_code == "ADV" else "Balance",
				self.amount, self.payment_reference or self.name,
			)
		except Exception:
			frappe.log_error(frappe.get_traceback(), f"a3_sola: lender milestone for {self.name}")


# ------------------------------------------------------------------ form actions
def share_jan_samarth_id(installation, reference, replaces=None):
	"""Put the Jan Samarth reference on the job, and on each of its loan applications whose
	Jan Samarth ID is blank - or is `replaces`, the reference it corrects (one typed before the
	approval letter came) - written directly, so a submitted application takes it too."""
	before = frappe.db.get_value("Solar Installation", installation, "jan_samarth_id")
	if before != reference:
		frappe.db.set_value("Solar Installation", installation, "jan_samarth_id", reference, update_modified=False)
	stale = [v for v in (replaces, before) if v and v != reference]
	for loan in frappe.get_all("Loan Application", filters={"solar_installation": installation, "docstatus": ["<", 2]},
			fields=["name", "jan_samarth_id"]):
		if not loan.jan_samarth_id or loan.jan_samarth_id in stale:
			frappe.db.set_value("Loan Application", loan.name, "jan_samarth_id", reference, update_modified=False)


def jan_samarth_reference(installation):
	"""The reference on the job's Jan Samarth task (DAL), if it has one."""
	return frappe.db.get_value("Installation Task", {"solar_installation": installation, "task_code": "DAL",
		"docstatus": ["<", 2], "approval_reference": ["is", "set"]}, "approval_reference", order_by="modified desc")


def _load(task, action="write"):
	doc = frappe.get_doc("Installation Task", task)
	doc.check_permission(action)
	return doc


def _save(doc):
	doc.flags.ignore_validate_update_after_submit = True
	doc.save()
	return doc


@frappe.whitelist()
def document_choices(task):
	"""The templates this task can generate: its own list, filtered to what is installed."""
	doc = _load(task, "read")
	codes = TASK_DOCUMENTS.get(doc.task_code, [])
	if not codes:
		return []
	rows = frappe.get_all(
		"Solar Document Template",
		filters={"template_code": ["in", codes], "company": doc.company, "is_active": 1},
		fields=["template_code", "document_name"],
	)
	return [{"code": r.template_code, "name": r.document_name} for r in rows]


@frappe.whitelist()
def generate(task, template_code, force=0):
	"""Generate a document for this task. The PDF attaches here and registers on the job."""
	doc = _load(task)
	result = documents.generate_document(
		doc.solar_installation, template_code, force=force,
		source_doctype=doc.doctype, source_name=doc.name,
	)
	row = next((r for r in doc.generated if r.template_code == result["template_code"]), None)
	if not row:
		row = doc.append("generated", {"template_code": result["template_code"]})
	row.update(
		{
			"solar_document_template": result["template_name"],
			"document_name": result["template"],
			"file": result["file_url"],
			"template_version": result["template_version"],
			"generated_on": frappe.utils.now_datetime(),
			"generated_by": frappe.session.user,
			"status": "Generated",
			"is_stale": 0,
		}
	)
	if doc.status == "Pending":
		doc.status = "In Progress"
	_save(doc)
	return result


@frappe.whitelist()
def attach_evidence(task, document_name, file_url, document_date=None, reference_no=None):
	doc = _load(task)
	if not (document_name and file_url):
		frappe.throw(_("A document name and a file are both needed."))
	doc.append(
		"uploads",
		{
			"document_name": document_name,
			"attachment": file_url,
			"document_date": document_date or today(),
			"reference_no": reference_no,
		},
	)
	if doc.status == "Pending":
		doc.status = "In Progress"
	_save(doc)
	return doc.name


@frappe.whitelist()
def start(task):
	doc = _load(task)
	if doc.status != "Pending":
		frappe.throw(_("Task {0} has already started.").format(doc.name))
	doc.status = "In Progress"
	doc.started_on = today()
	_save(doc)
	return doc.status


@frappe.whitelist()
def complete(task, completed_on=None):
	"""Status Completed, then submit - the submit is what completes the installation's row."""
	doc = _load(task)
	if doc.docstatus != 0:
		frappe.throw(_("Task {0} is already submitted.").format(doc.name))
	doc.status = "Completed"
	doc.completed_on = completed_on or today()
	doc.save()
	doc.submit()
	return doc.name


@frappe.whitelist()
def skip(task, reason=None):
	"""Not required after all. Manager-only when the installation's row is mandatory."""
	if not (reason or "").strip():
		frappe.throw(_("A reason is mandatory when skipping a task."))
	doc = _load(task)
	if doc.docstatus != 0:
		frappe.throw(_("Task {0} is already submitted.").format(doc.name))
	row = frappe.db.get_value(
		"Installation Stage Log",
		{"parent": doc.solar_installation, "stage_code": doc.task_code},
		"is_mandatory",
	)
	if row:
		from a3_sola.api.stages import _require_manager

		_require_manager(_("skip a mandatory task"))
	doc.status = "Skipped"
	doc.skip_reason = reason.strip()
	doc.save()
	doc.submit()
	return doc.name


@frappe.whitelist()
def pull_loan_tranche(task):
	"""Copy the bank's disbursement onto an advance or balance task, so the figure the bank
	wired is the figure recorded - typed once, on the loan, never twice."""
	doc = _load(task)
	if doc.task_code not in ("ADV", "BAL"):
		frappe.throw(_("Only an advance or balance task takes a bank tranche."))
	# The installation learns its loan on submit; a draft loan already carries the tranche.
	loan = (
		doc.loan_application
		or frappe.db.get_value("Solar Installation", doc.solar_installation, "loan_application")
		or frappe.db.get_value(
			"Loan Application", {"solar_installation": doc.solar_installation, "docstatus": ["<", 2]},
			"name", order_by="creation desc",
		)
	)
	if not loan:
		frappe.throw(_("This installation has no loan application."), title=_("Not Financed"))
	wanted = "Advance" if doc.task_code == "ADV" else "Balance"
	application = frappe.get_doc("Loan Application", loan)
	tranche = next((r for r in application.disbursements if r.tranche == wanted and flt(r.amount)), None)
	if not tranche:
		frappe.throw(_("{0} has no {1} tranche recorded yet.").format(loan, wanted.lower()))
	doc.payer = "Bank"
	doc.loan_application = loan
	doc.loan_tranche = wanted
	doc.amount = tranche.amount
	doc.paid_on = tranche.get("disbursement_date") or today()
	doc.payment_mode = "Loan Disbursement"
	doc.payment_reference = tranche.get("utr_or_reference")
	doc.bank_advice = tranche.get("bank_advice")
	if doc.status == "Pending":
		doc.status = "In Progress"
	_save(doc)
	return {"amount": doc.amount, "paid_on": str(doc.paid_on)}


def approval_letters(task):
	"""The digital approval letter's files: in the task's Digital Approval Letter field, attached
	to the task, or filed under its code on the job's document register - each file once."""
	files = [{"file_name": _("Digital Approval Letter"), "file_url": task.approval_letter}] if task.get("approval_letter") else []
	files += frappe.get_all("File", filters={"attached_to_doctype": "Installation Task", "attached_to_name": task.name,
		"is_folder": 0}, fields=["file_name", "file_url"], order_by="creation asc") if task.get("name") else []
	files += [{"file_name": r.document_name, "file_url": r.attachment} for r in frappe.get_all(
		"Installation Document", filters={"parent": task.solar_installation, "parenttype": "Solar Installation",
		"stage_code": "DAL", "attachment": ["is", "set"]}, fields=["document_name", "attachment"])]
	seen = set()
	return [f for f in files if not (f["file_url"] in seen or seen.add(f["file_url"]))]

