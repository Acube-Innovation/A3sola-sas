# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from a3_sola.www.a3solaportal.consumers.index import _pipeline_stages


class TestConsumerPipelineStage(FrappeTestCase):
	def test_stage_is_the_furthest_non_cancelled_linked_record(self):
		rows = [frappe._dict(name=name) for name in (
			"new", "surveyed", "designed", "eligible", "proposed", "quoted", "ordered", "project",
		)]
		records = {
			"Site Survey": [
				{"name": "survey-1", "solar_consumer": "surveyed"},
				{"name": "project-survey", "solar_consumer": "project"},
			],
			"Solar Design Estimate": [
				{"name": "estimate-1", "solar_consumer": "designed"},
				{"name": "project-estimate", "solar_consumer": "project"},
			],
			"Subsidy Eligibility Check": [{"name": "eligibility-1", "solar_consumer": "eligible"}],
			"Solar Proposal": [{"name": "proposal-1", "solar_consumer": "proposed"}],
			"Quotation": [
				{"name": "quote-1", "solar_consumer": "quoted"},
				{"name": "quote-2", "solar_consumer": "ordered"},
				{"name": "project-quote", "solar_consumer": "project"},
			],
			"Sales Order Item": [
				{"parent": "order-1", "prevdoc_docname": "quote-2"},
				{"parent": "project-order", "prevdoc_docname": "project-quote"},
			],
			"Sales Order": [{"name": "order-1"}, {"name": "project-order"}],
			"Solar Installation": [{"name": "project-1", "solar_consumer": "project"}],
		}

		def get_all(doctype, **_kwargs):
			return records.get(doctype, [])

		with patch.object(frappe, "get_all", side_effect=get_all):
			stages = _pipeline_stages(rows)

		self.assertEqual(stages, {
			"new": "Customer Created",
			"surveyed": "Site Survey",
			"designed": "Design Proposal",
			"eligible": "Eligibility Check",
			"proposed": "Solar Proposal",
			"quoted": "Quotation",
			"ordered": "Sales Order",
			"project": "Project",
		})
