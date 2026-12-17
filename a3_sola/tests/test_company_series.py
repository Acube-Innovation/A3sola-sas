# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Each company but the home one numbers its records in its own series (api/naming)."""

from unittest.mock import patch

from frappe.tests.utils import FrappeTestCase

from a3_sola.api import naming


class TestCompanySeries(FrappeTestCase):
	def test_abbreviation_follows_the_prefix(self):
		with patch.object(naming, "company_abbr", return_value="PRIM"):
			self.assertEqual(naming.with_company("SAL-QTN-.YYYY.-", None), "SAL-QTN-PRIM-.YYYY.-")
			self.assertEqual(naming.with_company("SOL-CON-.YYYY.-.#####", None), "SOL-CON-PRIM-.YYYY.-.#####")
			self.assertEqual(naming.with_company("HR-EMP-", None), "HR-EMP-PRIM-")

	def test_home_company_series_unchanged(self):
		with patch.object(naming, "company_abbr", return_value=""):
			self.assertEqual(naming.with_company("SAL-QTN-.YYYY.-", None), "SAL-QTN-.YYYY.-")
