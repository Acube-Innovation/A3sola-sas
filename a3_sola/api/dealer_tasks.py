# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Administration > Dealer Management: what a company's dealers may do on their own projects and sales.

Two kinds of setting, kept per company and, where an admin chooses, per dealer:

- a tick per task of the project task template. The company's unticked codes are stored on the
  Company (a3s_dealer_off_tasks, a JSON list); a company that has never saved the page keeps
  Accept Customer from its dealers and ticks the rest (partner_scope.DEALER_BARRED_TASKS). A
  ticked task the dealer opens, completes, skips or blocks on any project of his, given to him or
  not; an unticked one he only sees on the board (partner_scope.dealer_barred). Recording money
  stays with the company's staff, whatever is ticked.
- the sales controls (CONTROLS): whether he may raise sales orders, submit quotations, and cancel
  or delete his customers' quotations and orders. All on until an admin turns one off; enforced
  by partner_scope.dealer_refused in the Quotation and Sales Order permission check.

A dealer's own settings (Company.a3s_dealer_settings, JSON {"default": {control: 0|1},
"dealers": {user: {"off": [...], control: 0|1}}}) replace the company's whole, until reset.
"""

import json

import frappe
from frappe import _

from a3_sola.api import payment_tasks, task_defaults
from a3_sola.api.portal_users import require_admin

ROUTE = "/a3solaportal/dealer-tasks"
FIELD = "a3s_dealer_off_tasks"
SETTINGS_FIELD = "a3s_dealer_settings"
#: (key, label, what it allows) - each on unless turned off.
CONTROLS = (
	("sales_order", "Create sales orders", "Raise and submit sales orders from his quotations"),
	("submit_quotation", "Submit quotations", "Submit his quotations; else the company's staff do"),
	("cancel_delete", "Cancel or delete", "Cancel or delete his customers' quotations and sales orders"),
)
CONTROL_KEYS = tuple(c[0] for c in CONTROLS)


def session_company():
	from a3_sola.api.company_people import company_of_session

	return company_of_session()


def settings(company):
	value = frappe.db.get_value("Company", company, SETTINGS_FIELD) if company else None
	data = json.loads(value) if value else {}
	data.setdefault("default", {})
	data.setdefault("dealers", {})
	return data


def unticked(company=None):
	"""The task codes `company` (the session's when not given) keeps from its dealers by default."""
	from a3_sola.api.partner_scope import DEALER_BARRED_TASKS

	company = company or session_company()
	value = frappe.db.get_value("Company", company, FIELD) if company else None
	return set(json.loads(value)) if value else set(DEALER_BARRED_TASKS)


def effective(company, user=None):
	"""What dealer `user` may do in `company`: {"off": set of task codes, control: bool, ...,
	"own": whether these are his own settings}. Without `user`, the company default."""
	data = settings(company)
	own = data["dealers"].get(user) if user else None
	src = own if own is not None else data["default"]
	out = {"off": set(own["off"]) if own is not None else unticked(company), "own": own is not None}
	out.update({k: bool(src.get(k, 1)) for k in CONTROL_KEYS})
	return out


def dealers(company):
	"""The company's dealers, as [{"value": user, "label": name}], by name."""
	from a3_sola.api.company_people import people
	from a3_sola.api.partner_scope import DEALER, partner_kinds

	# Staff who also hold the dealer role are never treated as dealers (partner_kinds), so not listed.
	users = [u for u in frappe.get_all("Has Role", filters={"role": DEALER, "parenttype": "User"}, pluck="parent")
		if "dealer" in partner_kinds(u)]
	members = people(company)
	rows = frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1}, fields=["name", "full_name"])
	return sorted(({"value": r.name, "label": r.full_name or r.name} for r in rows if members is None or r.name in members),
		key=lambda d: d["label"].lower())


def _dealer_of(company, dealer):
	"""`dealer` when he is one of `company`'s dealers; "" for the company default."""
	if not dealer:
		return ""
	if dealer not in {d["value"] for d in dealers(company)}:
		frappe.throw(_("{0} is not one of your dealers.").format(dealer), title=_("Not a Dealer"))
	return dealer


def page_data(dealer=None):
	from a3_sola.www.a3solaportal.project_overview import BOARD_COLUMNS

	company = session_company()
	people = dealers(company)
	dealer = dealer if dealer in {d["value"] for d in people} else ""
	now = effective(company, dealer or None)
	scopes = [(label, scope) for label, scope, _icon in BOARD_COLUMNS]
	known = {scope for _label, scope in scopes}
	# A task with no (or an unknown) scope sits in the board's first column, as on the project board.
	rows = [{"code": t.stage_code, "name": t.stage_name, "on": t.stage_code not in now["off"],
		"scope": t.activity_scope if t.activity_scope in known else scopes[0][1],
		"money": payment_tasks.is_payment_task(t.stage_code)} for t in task_defaults.tasks()]
	own = set(settings(company)["dealers"])
	for d in people:
		d["own"] = d["value"] in own
	controls = [{"key": k, "label": label, "sub": sub, "on": now[k]} for k, label, sub in CONTROLS]
	return {"company": company, "tasks": rows, "scopes": scopes, "dealers": people, "dealer": dealer,
		"own": now["own"], "controls": controls}


@frappe.whitelist(methods=["POST"])
def save(off_codes, controls=None, dealer=None):
	"""Keep the tasks `off_codes` (a JSON list of task codes) and the sales controls `controls`
	(JSON {key: 0|1}; the ones left out stay as they are) for this company's dealers, or for
	`dealer` alone. Admins only, for their own company."""
	require_admin()
	company = session_company()
	if not company:
		frappe.throw(_("Choose your company first."), title=_("No Company"))
	dealer = _dealer_of(company, dealer)
	codes = set(json.loads(off_codes) if isinstance(off_codes, str) else off_codes or [])
	known = {t.stage_code for t in task_defaults.tasks()}
	unknown = codes - known
	if unknown:
		frappe.throw(_("Not project tasks: {0}").format(", ".join(sorted(unknown))))
	given = json.loads(controls) if isinstance(controls, str) else controls or {}
	data = settings(company)
	now = effective(company, dealer or None)
	picked = {k: 1 if given.get(k, now[k]) else 0 for k in CONTROL_KEYS}
	if dealer:
		data["dealers"][dealer] = {"off": sorted(codes), **picked}
	else:
		frappe.db.set_value("Company", company, FIELD, json.dumps(sorted(codes)))
		data["default"] = picked
	frappe.db.set_value("Company", company, SETTINGS_FIELD, json.dumps(data))
	frappe.flags.a3s_dealer_off = None
	return {"company": company, "dealer": dealer, "off": sorted(codes), "controls": picked}


@frappe.whitelist(methods=["POST"])
def reset(dealer):
	"""Drop `dealer`'s own settings: he follows the company's again. Admins only."""
	require_admin()
	company = session_company()
	dealer = _dealer_of(company, dealer)
	data = settings(company)
	data["dealers"].pop(dealer, None)
	frappe.db.set_value("Company", company, SETTINGS_FIELD, json.dumps(data))
	frappe.flags.a3s_dealer_off = None
	return {"company": company, "dealer": dealer}
