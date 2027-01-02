# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The "customer-ledger" report page. All logic is shared (api/portal_reports)."""

from a3_sola.api.portal_reports import report_context

no_cache = 1


def get_context(context):
	return report_context(context, "customer-ledger")
