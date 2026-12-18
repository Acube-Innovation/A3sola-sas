# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Complete task on a task's own page: its document done as its task reads it, and the task
with it, at once - a document its checklist still expects is named, not waited for
(tasks.complete_from_page)."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import today

from unittest.mock import patch

from a3_sola.api import stages, tasks
from a3_sola.tests.solar_operations.fixtures import make_installation
from a3_sola.tests.solar_operations.test_document_pack import make_pack
from a3_sola.tests.solar_operations.test_tasks import make_task, task_row


class TestCompleteFromPage(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.installation = make_installation()

	def tearDown(self):
		frappe.db.rollback()

	def test_a_task_is_completed_with_its_document(self):
		task = make_task(self.installation, "ADV", amount=1000, paid_on=today())
		r = tasks.complete_from_page("installation-tasks", task.name)
		self.assertIn("/projects/", r["route"])
		row, _inst = task_row(self.installation, "ADV")
		self.assertEqual(row.status, "Completed")
		task.reload()
		self.assertEqual((task.docstatus, task.status), (1, "Completed"))
		# Once done, completing again just goes back to the project.
		self.assertTrue(tasks.complete_from_page("installation-tasks", task.name).get("already"))

	def test_a_task_completes_and_names_the_documents_still_to_add(self):
		inst = frappe.get_doc("Solar Installation", self.installation.name)
		missing = tasks.missing_documents(inst, "PORTUPD")
		self.assertIn("DCR certificate", missing)
		task = make_task(self.installation, "PORTUPD")
		# The task's own evidence is on its form, as a required field is; the register's
		# checklist row for it is still empty.
		task.db_set("dcr_certificate", "/private/files/dcr.pdf")
		r = tasks.complete_from_page("installation-tasks", task.name)
		self.assertEqual(r["missing"], missing)
		row, _inst = task_row(self.installation, "PORTUPD")
		self.assertEqual(row.status, "Completed")

	def test_an_empty_pack_does_not_hold_its_task(self):
		for pack_type, code in (("KSEB Form 2", "FRM2"), ("KSEB Form 3", "KFORMS")):
			pack = make_pack(self.installation, pack_type)
			tasks.complete_from_page("document-packs", pack.name)
			row, _inst = task_row(self.installation, code)
			self.assertEqual((row.status, row.task_document), ("Completed", pack.name))
			# A draft still, so its papers can be added - and saving it keeps the task done.
			pack.reload()
			self.assertEqual((pack.docstatus, pack.status), (0, "Completed"))
			pack.append("uploads", {"document_name": "Signed", "attachment": "/files/signed.pdf"})
			pack.save(ignore_permissions=True)
			self.assertEqual(task_row(self.installation, code)[0].status, "Completed")

	def test_evidence_not_attached_does_not_hold_the_task(self):
		task = make_task(self.installation, "MTR")
		tasks.complete_from_page("installation-tasks", task.name)
		self.assertEqual(task_row(self.installation, "MTR")[0].status, "Completed")
		task.reload()
		self.assertEqual(task.docstatus, 0)
		task.save(ignore_permissions=True)

	def test_the_half_payment_still_holds(self):
		pack = make_pack(self.installation, "KSEB Form 3")
		with patch.object(stages, "half_paid_lock", return_value="Waiting for 50%"), \
				self.assertRaises(frappe.ValidationError):
			tasks.complete_from_page("document-packs", pack.name)
		self.assertNotEqual(task_row(self.installation, "KFORMS")[0].status, "Completed")
