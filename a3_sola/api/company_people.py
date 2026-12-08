# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Who works in a company: the people a list, a picker or a notification may name there.

Several companies share one site, and a person may work in more than one. A person is of
a company when
- they have an enabled membership of it (Company Membership), or
- they have no membership anywhere (made before memberships) and their Company user
  permission is this company - or, with none, it is the site's own company.

The same rule as the Users page (portal_users.users). Every place that offers people -
the task, survey, claimant and owner pickers, the role holders a task or an escalation goes
to - reads it here, so one company's people never show in another's lists.
"""

import frappe


def company_of_session():
	"""The company the signed-in user is working in now."""
	from a3_sola.api.portal_users import _company

	return _company()


def people(company=None):
	"""The set of users of `company` (the session's when not given), or None when there is
	no company to go by - a list is then left as it is."""
	company = company or company_of_session()
	if not company:
		return None
	cache = getattr(frappe.local, "a3s_company_people", None)
	if cache is None:
		cache = frappe.local.a3s_company_people = {}
	if company in cache:
		return cache[company]
	members = frappe.get_all("Company Membership", fields=["user", "company", "enabled"])
	here = {m.user for m in members if m.company == company and m.enabled}
	anywhere = {m.user for m in members}
	permitted = {}
	for row in frappe.get_all("User Permission", filters={"allow": "Company"}, fields=["user", "for_value"]):
		permitted.setdefault(row.user, []).append(row.for_value)
	default = frappe.db.get_single_value("Global Defaults", "default_company")
	legacy = {u for u in frappe.get_all("User", pluck="name")
		if u not in anywhere and company in (permitted.get(u) or [default])}
	cache[company] = here | legacy
	return cache[company]


def only(users, company=None, session=True):
	"""`users` (names, or rows with .name or ["value"]) kept to the company's people, order kept.
	`session=False` (background work: escalations, alerts) goes by `company` alone, never the
	signed-in user's, and keeps the list as it is when there is none."""
	allowed = people(company) if (company or session) else None
	if allowed is None:
		return list(users)

	def key(u):
		if isinstance(u, str):
			return u
		return u.get("name") or u.get("value") or u.get("user")

	return [u for u in users if key(u) in allowed]


def company_of(doctype, name):
	"""The company a record is of, where it has a company field."""
	if not (doctype and name) or not frappe.get_meta(doctype).has_field("company"):
		return None
	return frappe.db.get_value(doctype, name, "company")
