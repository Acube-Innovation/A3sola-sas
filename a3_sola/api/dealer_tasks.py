# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Dealer Tasks: which project tasks a company's dealers may work on their own
projects.

A tick per task of the project task template, kept per company: the unticked codes are stored
on the Company (a3s_dealer_off_tasks, a JSON list). A company that has never saved the page
keeps Accept Customer from its dealers and ticks the rest (partner_scope.DEALER_BARRED_TASKS).
A ticked task the dealer opens, completes, skips or blocks on any project of his, given to him
or not; an unticked one he only sees on the board (partner_scope.dealer_barred). Recording
money stays with the company's staff, whatever is ticked.
"""

import json

import frappe
from frappe import _

from a3_sola.api import payment_tasks, task_defaults
from a3_sola.api.portal_users import require_admin

ROUTE = "/a3solaportal/dealer-tasks"
FIELD = "a3s_dealer_off_tasks"


def session_company():
	from a3_sola.api.company_people import company_of_session

	return company_of_session()


def unticked(company=None):
	"""The task codes `company` (the session's when not given) keeps from its dealers."""
	from a3_sola.api.partner_scope import DEALER_BARRED_TASKS

	company = company or session_company()
	value = frappe.db.get_value("Company", company, FIELD) if company else None
	return set(json.loads(value)) if value else set(DEALER_BARRED_TASKS)


def page_data():
	company = session_company()
	off = unticked(company)
	rows = [{"code": t.stage_code, "name": t.stage_name, "on": t.stage_code not in off,
		"money": payment_tasks.is_payment_task(t.stage_code)} for t in task_defaults.tasks()]
	return {"company": company, "tasks": rows}


@frappe.whitelist(methods=["POST"])
def save(off_codes):
	"""Keep the tasks `off_codes` (a JSON list of task codes) from this company's dealers; tick
	every other one. Admins only, for their own company."""
	require_admin()
	company = session_company()
	if not company:
		frappe.throw(_("Choose your company first."), title=_("No Company"))
	codes = set(json.loads(off_codes) if isinstance(off_codes, str) else off_codes or [])
	known = {t.stage_code for t in task_defaults.tasks()}
	unknown = codes - known
	if unknown:
		frappe.throw(_("Not project tasks: {0}").format(", ".join(sorted(unknown))))
	frappe.db.set_value("Company", company, FIELD, json.dumps(sorted(codes)))
	frappe.flags.a3s_dealer_off = None
	return {"company": company, "off": sorted(codes)}
