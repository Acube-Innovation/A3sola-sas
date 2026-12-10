# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Building a job's tasks from the template, and deriving its status from them.

Transitions - completing, skipping, blocking, linking a task to its document - are covered
in test_tasks.py. This file holds the engine to the shape of the task set.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate

from a3_sola.setup import seed_stages
from a3_sola.tests.fixtures import default_company, make_consumer, make_estimate, make_survey
from a3_sola.tests.solar_operations.fixtures import make_installation


def task(installation, code):
	"""One task row, found by its code, never by position."""
	return next(row for row in installation.stages if row.stage_code == code)


class TestTaskSet(FrappeTestCase):
	def test_every_task_in_the_seed_is_on_the_job(self):
		installation = make_installation()
		codes = [row.stage_code for row in installation.stages]
		self.assertEqual(codes, seed_stages.TASK_CODES)
		self.assertEqual(codes[0], "ORD")
		self.assertEqual(codes[-1], "DBT")
		self.assertNotIn("GREV", codes)  # the Google review is part of the Customer Review

	def test_every_task_names_the_document_it_runs_in(self):
		"""The Task button has nothing to open for a row that does not say where it runs."""
		installation = make_installation()
		for row in installation.stages:
			self.assertTrue(row.task_doctype, f"{row.stage_code} has no executing doctype")
			self.assertTrue(frappe.db.exists("DocType", row.task_doctype), row.task_doctype)

	def test_self_funded_job_pre_skips_the_bank_tasks_with_a_reason(self):
		"""Skipped, not omitted - an auditor needs to see why there is no bank letter."""
		installation = make_installation(is_financed=0)
		skipped = {r.stage_code: r.skip_reason for r in installation.stages if r.status == "Skipped"}
		for code in ("LOAN", "BCOM"):
			self.assertIn(code, skipped)
			self.assertIn("Self-funded", skipped[code])
		# The advance and the balance are paid either way; only who pays changes.
		self.assertNotIn("ADV", skipped)
		self.assertNotIn("BAL", skipped)

	def test_financed_job_keeps_the_bank_tasks(self):
		installation = make_installation(is_financed=1)
		statuses = {r.stage_code: r.status for r in installation.stages}
		for code in ("LOAN", "BCOM"):
			self.assertNotEqual(statuses[code], "Skipped")

	def test_unsubsidised_job_pre_skips_the_portal_and_subsidy_tasks(self):
		consumer = make_consumer(avg_consumption_units=750, sanctioned_load_kw=5)
		survey = make_survey(consumer, segments=((240, True),))
		estimate = make_estimate(consumer, survey, subsidy_scheme=None, submit=True)
		installation = make_installation(consumer, estimate, subsidy_scheme=None)
		skipped = {r.stage_code for r in installation.stages if r.status == "Skipped"}
		for code in ("NPA", "PORTUPD", "SUBREQ", "CORR", "DBT"):
			self.assertIn(code, skipped)

	def test_small_job_pre_skips_the_inspectorate(self):
		"""CEIG applies above a configurable capacity threshold, not to every job."""
		installation = make_installation()
		ceig = task(installation, "CEIG")
		self.assertEqual(ceig.status, "Skipped")
		self.assertIn("threshold", ceig.skip_reason.lower())

	def test_rental_meter_pre_skips_the_purchase_tasks(self):
		installation = make_installation(net_meter_mode="Availed from DISCOM on Rental")
		for code in ("MTR", "MTRPAY"):
			self.assertEqual(task(installation, code).status, "Skipped")

	def test_meter_modes_default_to_not_installed_and_the_company_solar_meter_mode(self):
		frappe.db.set_value("Company", default_company(), "default_solar_meter_mode", "Not Installed")
		installation = make_installation(net_meter_mode=None, solar_meter_mode=None)
		self.assertEqual(installation.net_meter_mode, "Not Installed")
		self.assertEqual(installation.solar_meter_mode, "Not Installed")

		frappe.db.set_value("Solar Installation", installation.name,
			{"net_meter_mode": None, "solar_meter_mode": None})
		from a3_sola.www.a3solaportal.collections import edit_fields_for

		groups = edit_fields_for(frappe.get_doc("Solar Installation", installation.name))
		fields = {f["fieldname"]: f for g in groups for s in g["sections"] for f in s["fields"]}
		self.assertEqual(fields["net_meter_mode"]["value"], "Not Installed")
		self.assertEqual(fields["solar_meter_mode"]["value"], "Not Installed")

	def test_the_plan_starts_each_group_together(self):
		installation = make_installation()
		planned = {r.stage_code: r for r in installation.stages if r.status != "Skipped"}
		start = getdate(installation.execution_start_date or installation.order_date)
		first = [r for c, r in planned.items() if c in seed_stages.START_ON_ADVANCE]
		self.assertTrue(first)
		self.assertEqual({getdate(r.planned_start_date) for r in first}, {start})
		half = max(getdate(r.planned_date) for r in first)
		rest = [r for c, r in planned.items() if c in seed_stages.START_AT_HALF]
		self.assertEqual({getdate(r.planned_start_date) for r in rest}, {half})
		if "SUPINV" in planned and "SERIAL" in planned:
			self.assertEqual(getdate(planned["SERIAL"].planned_start_date), getdate(planned["SUPINV"].planned_date))
		for row in planned.values():
			self.assertEqual(getdate(row.planned_date), add_days(getdate(row.planned_start_date), row.sla_days or 0))

	def test_skipped_tasks_take_no_time_in_the_plan(self):
		installation = make_installation(is_financed=0)
		row = task(installation, "LOAN")
		self.assertEqual(row.status, "Skipped")
		self.assertIsNone(row.planned_start_date)
		self.assertIsNone(row.planned_date)

	def test_moving_the_start_date_replans_every_task(self):
		installation = make_installation()
		first = task(installation, "ORD")
		installation.execution_start_date = add_days(getdate(installation.order_date), 10)
		installation.save()
		self.assertEqual(getdate(first.planned_start_date), getdate(installation.execution_start_date))

	def test_the_register_expects_documents_for_every_task_skipped_ones_included(self):
		"""A skipped task can be un-skipped; its expected documents should be waiting."""
		installation = make_installation(is_financed=0)
		codes = {r.stage_code for r in installation.documents}
		self.assertIn("ORD", codes)
		self.assertIn("FRM2", codes)
		self.assertIn("KFORMS", codes)
		self.assertIn("LOAN", codes)
		self.assertTrue(all(r.document_kind == "Expected" for r in installation.documents))

	def test_no_task_is_anchored_to_another(self):
		installation = make_installation()
		self.assertFalse([r.stage_code for r in installation.stages if r.due_anchor_task])


class TestDerivedStatus(FrappeTestCase):
	def test_nothing_starts_on_submit(self):
		"""Tasks are independent. A job begins with every task Pending and nobody's focus forced."""
		installation = make_installation()
		self.assertFalse([r for r in installation.stages if r.status == "In Progress"])
		self.assertEqual(installation.status, "In Progress")
		self.assertEqual(installation.overall_progress_percent, 0)
		self.assertEqual(installation.current_stage, "Order Received")

	def test_the_focus_task_is_the_first_open_one(self):
		installation = make_installation()
		task(installation, "ORD").status = "Completed"
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertEqual(installation.current_stage, "Form 1 Generation")

	def test_a_blocked_task_takes_the_focus_wherever_it_sits(self):
		installation = make_installation()
		task(installation, "KFORMS").status = "Blocked"
		task(installation, "KFORMS").blocked_reason = "Section office closed for audit"
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertEqual(installation.status, "Blocked")
		self.assertEqual(installation.current_stage, "Form 3 Submission")
		self.assertEqual(installation.blocking_party, "Internal")

	def test_awaiting_external_only_when_every_active_task_is_external(self):
		installation = make_installation()
		task(installation, "CEIG").status = "In Progress"
		task(installation, "CEIG").skip_reason = None
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertEqual(installation.status, "Awaiting External")

		task(installation, "FRM1").status = "In Progress"
		installation.save(ignore_permissions=True)
		self.assertEqual(installation.status, "In Progress")

	def test_progress_counts_only_applicable_mandatory_tasks(self):
		installation = make_installation()
		task(installation, "ORD").status = "Completed"
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertGreater(installation.overall_progress_percent, 0)
		self.assertLess(installation.overall_progress_percent, 100)

	def test_closed_when_every_mandatory_task_is_done(self):
		installation = make_installation()
		for row in installation.stages:
			if row.status != "Skipped" and row.is_mandatory:
				row.status = "Completed"
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertEqual(installation.status, "Closed")

	def test_a_started_task_is_due_its_sla_after_its_start(self):
		installation = make_installation()
		row = task(installation, "FRM2")
		row.status, row.actual_start_date, row.due_date = "In Progress", frappe.utils.today(), None
		installation.flags.ignore_validate_update_after_submit = True
		installation.save(ignore_permissions=True)
		self.assertEqual(str(task(installation, "FRM2").due_date), frappe.utils.add_days(frappe.utils.today(), row.sla_days))
