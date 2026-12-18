# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The lead report's buckets. No database: run with `env/bin/python -m unittest`."""

import unittest

from a3_sola.www.a3solaportal.leads.report import outcome


class TestLeadOutcome(unittest.TestCase):
	def test_buckets(self):
		self.assertEqual(outcome({"status": "Lead", "solar_lead_status": "In Discussion"}), "pending")
		self.assertEqual(outcome({"status": "Lead", "solar_lead_status": "Not Interested"}), "lost")
		self.assertEqual(outcome({"status": "Lead", "solar_lead_status": "No Feasibility"}), "lost")
		self.assertEqual(outcome({"status": "Do Not Contact"}), "lost")
		self.assertEqual(outcome({"status": "Converted", "solar_lead_status": "New"}), "converted")
		# A customer record wins over a later "lost" status.
		self.assertEqual(outcome({"solar_consumer": "SC-1", "solar_lead_status": "Not Interested"}), "converted")
