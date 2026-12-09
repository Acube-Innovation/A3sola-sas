# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Statutory fees paid on the customer's behalf, and the 80% refund.

The client pays the DISCOM and recovers it against receipts; 80% of the registration base
comes back after commissioning. Today that is tracked nowhere. Every amount here is
resolved from the fee schedule and never typed.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, flt, getdate, today

from a3_sola.api import stages, statutory
from a3_sola.api.naming import set_name
from a3_sola.api.permissions import assert_same_company
from a3_sola.api.settings import get_int

LINKS = (("solar_installation", "Solar Installation"), ("solar_consumer", "Solar Consumer"))


class StatutoryFeePayment(Document):
	def autoname(self):
		set_name(self, "statutory_fee_payment_series_prefix", ".YYYY.-.#####", fallback="SOL-SFP")

	def validate(self):
		self.default_quick_fields()
		self.stamp_task()
		assert_same_company(self, LINKS)
		self.resolve_amounts()
		self.compute_reimbursement()
		self.compute_refund()
		self.require_receipt()
		self.complete_when_paid()

	def default_quick_fields(self):
		"""The task's short form asks only whether it is paid: who paid and when follow."""
		self.paid_by = self.paid_by or "Company on Behalf of Customer"
		# "I paid" is the company's payment, made from someone's own pocket: what the customer
		# paid directly is nobody's to claim back.
		if self.paid_by != "Company on Behalf of Customer":
			self.claim_reimbursement = 0
		if not self.payment_date:
			self.payment_date = today()

	def complete_when_paid(self):
		"""Payment completed means done: a draft ticked so is submitted on save, which is
		what completes its task on the project board."""
		if self.docstatus == 0 and self.payment_completed and not self.flags.completing:
			self.flags.submit_on_update = True

	def on_update(self):
		self.raise_reimbursement()
		if self.flags.submit_on_update and self.docstatus == 0:
			self.flags.submit_on_update = False
			self.flags.completing = True
			self.submit()

	def raise_reimbursement(self):
		"""Paid out of pocket: the claim goes for approval once the payment is recorded as
		completed, once - its link here says it has been raised."""
		if not (self.claim_reimbursement and self.payment_completed) or self.reimbursement:
			return
		if not flt(self.amount_gross):
			frappe.throw(_("The fee has no amount on the fee schedule, so it cannot be claimed back."), frappe.ValidationError)
		from a3_sola.solar_operations.doctype.expense_reimbursement.expense_reimbursement import raise_claim

		claim = raise_claim(
			self.solar_installation, self.task_code, self.amount_gross,
			_("{0} - Rs. {1}").format(_(self.fee_type), frappe.utils.fmt_money(self.amount_gross, precision=0)),
			expense_date=self.payment_date, remarks=self.remarks, receipt=self.receipt or self._uploaded_receipt(),
			source_doctype=self.doctype, source_document=self.name,
		)
		self.db_set("reimbursement", claim.name, update_modified=False)

	def _uploaded_receipt(self):
		"""The receipt uploaded on the task's Documents, when it was not attached here."""
		rows = frappe.get_all("Installation Document", filters={"parent": self.solar_installation,
			"parenttype": "Solar Installation", "stage_code": self.task_code, "attachment": ["is", "set"]},
			fields=["attachment"], order_by="modified desc", limit=1)
		return rows[0].attachment if rows else None

	def resolve_amounts(self):
		"""Never typed. A typed fee is how the client's templates drifted apart."""
		installation = frappe.get_cached_doc("Solar Installation", self.solar_installation)
		fees = statutory.get_statutory_fees(
			installation.discom,
			installation.connection_type or "Single Phase",
			installation.capacity_kw,
			installation.net_meter_mode or "Purchased by Customer",
			on_date=self.payment_date,
			company=self.company,
		)
		self.statutory_fee_schedule = fees["schedule"]

		if self.fee_type == "Application Fee":
			self.amount_base = fees["application_fee_base"]
			self.amount_gst = fees["application_fee_gst"]
			self.amount_gross = fees["application_fee_gross"]
			self.refundable_amount = 0
		elif self.fee_type == "Registration Fee":
			self.amount_base = fees["registration_fee_base"]
			self.amount_gst = fees["registration_fee_gst"]
			self.amount_gross = fees["registration_fee_gross"]
			self.refundable_amount = fees["registration_refundable"]
		elif self.fee_type == "Net Meter Charge":
			self.amount_base = fees["net_meter_charge"]
			self.amount_gst = 0
			self.amount_gross = fees["net_meter_charge"]
			self.refundable_amount = 0

	def compute_reimbursement(self):
		if self.paid_by != "Company on Behalf of Customer":
			self.reimbursable_from_customer = 0
			self.reimbursement_status = "Not Applicable"
			return
		self.reimbursable_from_customer = flt(self.amount_gross)
		recovered = flt(self.reimbursed_amount)
		if not recovered:
			self.reimbursement_status = "Pending"
		elif recovered < flt(self.reimbursable_from_customer):
			self.reimbursement_status = "Partially Recovered"
		else:
			self.reimbursement_status = "Fully Recovered"

	def compute_refund(self):
		if self.fee_type != "Registration Fee":
			self.refund_status = "Not Due"
			return
		self.refund_variance = flt(self.refund_received_amount) - flt(self.refundable_amount) if self.refund_received_on else 0

		if self.refund_received_on:
			self.refund_status = (
				"Short Received" if flt(self.refund_received_amount) < flt(self.refundable_amount) else "Received"
			)
		elif self.refund_claimed_on:
			self.refund_status = "Claimed"
		elif self._refund_due():
			self.refund_status = "Due"
		else:
			self.refund_status = "Not Due"

	def _refund_due(self):
		"""Due once commissioning is complete plus the configured lead time."""
		commissioned = frappe.db.get_value(
			"Installation Stage Log",
			{"parent": self.solar_installation, "stage_code": "COMM", "status": "Completed"},
			"actual_completion_date",
		)
		if not commissioned:
			return False
		lead = get_int("refund_claim_lead_days_after_commissioning", 15) or 15
		return getdate(today()) >= add_days(getdate(commissioned), lead)

	def require_receipt(self):
		# A payment confirmed on the task's short form takes its receipt as an option, on the
		# task's Documents.
		if self.payment_completed:
			return
		if self.paid_by == "Company on Behalf of Customer" and self.docstatus == 1 and not self.receipt:
			frappe.throw(
				_("Attach the payment receipt. Without it the amount cannot be reimbursed by the customer."),
				title=_("Receipt Required"),
			)

	def stamp_task(self):
		"""Which task this payment is, and the window it opens. Derived, not chosen."""
		from a3_sola.api.tasks import FEE_TASKS

		self.task_code = FEE_TASKS.get(self.fee_type)
		if not self.assigned_by:
			self.assigned_by = frappe.session.user
		if self.fee_type == "Application Fee" and self.payment_date:
			# The day Form 1 lapses (api/form_validity): a month from the feasibility report, or
			# from this payment where its date is not on file yet.
			from a3_sola.api import form_validity

			form = form_validity.FORMS[0]
			start = form_validity.form1_starts_on(self.solar_installation) if self.get("solar_installation") else None
			self.form2_due_date = frappe.utils.add_months(start or self.payment_date, form_validity.months_of(form))
		else:
			self.form2_due_date = None

	def on_submit(self):
		self.push_to_installation()
		# PHASE 3 CONTRACT: the reimbursement receivable registers here.
		stages.on_statutory_fee_recorded(self)

	def before_update_after_submit(self):
		"""The refund is claimed and received months later; recompute before the write."""
		self.compute_reimbursement()
		self.compute_refund()

	def on_update_after_submit(self):
		self.push_to_installation()
		if self.refund_received_on:
			stages.on_statutory_refund_received(self)

	def push_to_installation(self):
		updates = {"refund_status": self.refund_status}
		if self.fee_type == "Registration Fee":
			updates["registration_fee_paid_on"] = self.payment_date
			updates["refund_received_amount"] = flt(self.refund_received_amount)
		frappe.db.set_value("Solar Installation", self.solar_installation, updates, update_modified=False)
