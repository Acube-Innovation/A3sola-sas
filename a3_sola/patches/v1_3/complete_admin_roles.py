"""Every company admin holds the whole admin profile: admins made by role (a Solar CRM Manager
picked by hand) lacked ERPNext's Sales, Stock, Purchase and Accounts roles, and the portal
refused them delivery notes, purchases and stock. Saving the User runs
memberships.complete_admin_roles, which adds only what is missing."""

import frappe

from a3_sola.api.memberships import ADMIN_ROLE, DOCTYPE


def execute():
	users = set(frappe.get_all(DOCTYPE, filters={"is_admin": 1}, pluck="user"))
	users |= set(frappe.get_all("Has Role", filters={"parenttype": "User", "role": ADMIN_ROLE}, pluck="parent"))
	for user in sorted(users):
		if not frappe.db.exists("User", user):
			continue
		doc = frappe.get_doc("User", user)
		doc.flags.a3s_skip_quota = True
		doc.save(ignore_permissions=True)
