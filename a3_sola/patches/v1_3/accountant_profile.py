"""Accountants already on the Solar Employee profile move to the Solar Accountant one."""

import frappe

from a3_sola.api import memberships
from a3_sola.api.task_assignees import ACCOUNTS_ROLE, ROLE_DESIGNATIONS, _designated
from a3_sola.setup.employee_profile import ACCOUNTANT_PROFILE, EMPLOYEE_PROFILE, ensure


def execute():
	if not ensure():
		return
	designations = ROLE_DESIGNATIONS[ACCOUNTS_ROLE]
	for name in _designated(designations):
		rows = frappe.get_all(memberships.DOCTYPE, filters={"user": name}, fields=["name", "designation"])
		employee = frappe.db.get_value("Employee", {"user_id": name, "status": "Active"}, "designation")
		# A login in several companies is an accountant only where designated one.
		for row in rows:
			m = frappe.get_doc(memberships.DOCTYPE, row.name)
			if m.role_profile == EMPLOYEE_PROFILE and (m.designation or employee) in designations:
				m.role_profile = ACCOUNTANT_PROFILE
				m.set("roles", [{"role": r} for r in memberships.clean_roles(memberships.profile_roles(ACCOUNTANT_PROFILE))])
				m.save(ignore_permissions=True)
		if not rows and frappe.db.get_value("User", name, "role_profile_name") == EMPLOYEE_PROFILE:
			user = frappe.get_doc("User", name)
			user.role_profile_name = ACCOUNTANT_PROFILE
			user.save(ignore_permissions=True)
