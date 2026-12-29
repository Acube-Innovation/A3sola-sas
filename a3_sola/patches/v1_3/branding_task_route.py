"""The onboarding checklist's Branding task links to Quotation Format (logo and letterhead)."""

import frappe


def execute():
	frappe.db.sql("""update `tabTenant Onboarding Task` set route = '/a3solaportal/quotation-format'
		where task_code = 'BRANDING' and ifnull(route, '') = ''""")
