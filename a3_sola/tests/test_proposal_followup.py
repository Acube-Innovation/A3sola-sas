"""The follow-up stages of a sent proposal: when each falls due and when it is done."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import getdate

from a3_sola.api import outreach

SENT = "2026-01-10 12:00:00"


def log(step, when="2026-01-10 13:00:00"):
	return frappe._dict(outreach_step=step, contact_datetime=when)


class TestProposalFollowup(FrappeTestCase):
	def test_days_count_from_sending(self):
		rows = outreach.stages(SENT, [], outreach.FOLLOWUP_DAYS)
		self.assertEqual([r[1] for r in rows], [getdate(d) for d in ("2026-01-10", "2026-01-11", "2026-01-13", "2026-01-17")])

	def test_done_up_to_the_latest_stage_logged_after_sending(self):
		done = lambda *rows: [r[2] for r in outreach.stages(SENT, rows, outreach.FOLLOWUP_DAYS)]
		step2 = outreach.STAGES[1]
		self.assertEqual(done(log(step2, "2026-01-09 09:00:00"), log(outreach.SENT_STEP)), [False] * 4)
		self.assertEqual(done(log(step2)), [True, True, False, False])

	def test_days_refused(self):
		self.assertEqual(outreach.parse_days("0, 2,5,9"), (0, 2, 5, 9))
		for text in ("", "1,2,3", "0,3,1,7", "0,1,3,x", "0,1,3,999"):
			self.assertIsNone(outreach.parse_days(text))
