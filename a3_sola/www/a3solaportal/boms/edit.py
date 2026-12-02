# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""One BOM, created or edited: what an Item is built from (api/portal_catalog). `?name=` edits one, none adds a
new one; `?item=` starts one for that Item. Admins only."""

import frappe

from a3_sola.api import portal_catalog
from a3_sola.api.portal_users import require_admin
from a3_sola.www.a3solaportal import fill_shell, require_login

no_cache = 1


def get_context(context):
	args = frappe.form_dict
	require_login("/a3solaportal/boms/edit" + ("?name=" + args.name if args.get("name") else ""))
	require_admin()
	data = portal_catalog.bom(name=args.get("name") or None, copy_of=args.get("copy") or None, item=args.get("item") or None)
	title = data["name"] if data["name"] else ("Copy of " + data["copy_of"] if data.get("copy_of") else "New BOM")
	fill_shell(
		context,
		active_route="/a3solaportal/boms",
		page_title=title,
		crumbs=[{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "BOMs", "href": "/a3solaportal/boms"}, {"label": title}],
	)
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.data = data
	context.page_name = title
	return context
