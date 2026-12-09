# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Form 1 lasts a month from its feasibility report, Form 2 six months from its submission; each
is warned daily before it lapses."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, getdate, today

from a3_sola.api import form_validity
from a3_sola.tests.solar_operations.fixtures import make_installation


def _set(installation, code, **values):
	frappe.db.set_value("Installation Stage Log", {"parent": installation, "stage_code": code}, values)


class TestFormValidity(FrappeTestCase):
	def setUp(self):
		self.job = make_installation().name

	def lapse_form1_in(self, days):
		"""A feasibility report dated so that Form 1 lapses `days` from today, Form 2 not yet in."""
		_set(self.job, "FRM2", status="In Progress")
		with patch.object(form_validity, "form1_starts_on", return_value=getdate(add_days(add_months(today(), -1), days))):
			form_validity.refresh(self.job)

	def test_form1_counts_from_the_feasibility_report(self):
		received = add_days(today(), -4)
		task = frappe.new_doc("Installation Task")
		task.update({"solar_installation": self.job, "task_code": "FRM1", "feasibility_received_on": received})
		task.flags.ignore_validate = task.flags.ignore_mandatory = True
		task.db_insert()
		self.assertEqual(form_validity.form1_starts_on(self.job), getdate(received))
		form_validity.refresh(self.job)
		self.assertEqual(getdate(frappe.db.get_value("Solar Installation", self.job, "form2_due_on")),
			getdate(add_months(received, 1)))

	def test_no_countdown_before_the_feasibility_report(self):
		self.assertIsNone(form_validity.form1_starts_on(self.job))
		form_validity.refresh(self.job)
		self.assertFalse(frappe.db.get_value("Solar Installation", self.job, "form2_due_on"))

	def test_form2_lapses_six_months_after_its_submission(self):
		submitted = add_days(today(), -10)
		_set(self.job, "FRM2", status="Completed", actual_completion_date=submitted)
		form_validity.refresh(self.job)
		self.assertEqual(getdate(frappe.db.get_value("Solar Installation", self.job, "form3_due_on")),
			getdate(add_months(submitted, 6)))

	def test_no_warning_before_the_window(self):
		self.lapse_form1_in(25)
		(row,) = form_validity.status(self.job)
		self.assertFalse(row.alerting)

	def test_the_warning_inside_the_window_names_the_days_and_the_next_form(self):
		self.lapse_form1_in(20)
		(row,) = form_validity.status(self.job)
		self.assertTrue(row.alerting)
		self.assertIn("expires in 20 days", row.text)
		self.assertIn("Submit Form 2", row.text)

	def test_the_warning_ends_when_the_next_form_is_in(self):
		self.lapse_form1_in(5)
		_set(self.job, "FRM2", status="Completed", actual_completion_date=today())
		self.assertEqual([r.form.key for r in form_validity.status(self.job)], ["form2"])

	def test_a_task_page_shows_only_its_own_forms_warning(self):
		self.lapse_form1_in(5)
		self.assertTrue(form_validity.banners(self.job, "FRM2"))
		self.assertEqual(form_validity.banners(self.job, "DSGN"), [])
		self.assertEqual(form_validity.banners(self.job, "KFORMS"), [])

	def test_one_todo_a_day_and_yesterdays_is_closed(self):
		self.lapse_form1_in(5)
		user = frappe.get_all("User", filters={"enabled": 1, "user_type": "System User",
			"name": ["not in", ["Administrator", "Guest"]]}, pluck="name", limit=1)[0]
		frappe.db.set_value("Solar Installation", self.job, "project_manager", user)
		job = frappe.db.get_value("Solar Installation", self.job, ["name", "consumer_name", "project_manager"], as_dict=True)
		(row,) = form_validity.status(self.job)
		self.assertEqual(form_validity._alert(job, row), 1)
		self.assertEqual(form_validity._alert(job, row), 0, "warned twice in a day")
		todos = frappe.get_all("ToDo", filters={"reference_name": self.job, "status": "Open",
			"description": ["like", "Form 1 validity:%"]}, pluck="name")
		frappe.db.set_value("ToDo", {"name": ["in", todos]}, "date", add_days(today(), -1))
		form_validity._alert(job, row)
		self.assertEqual(frappe.db.count("ToDo", {"name": ["in", todos], "status": "Closed"}), len(todos))
