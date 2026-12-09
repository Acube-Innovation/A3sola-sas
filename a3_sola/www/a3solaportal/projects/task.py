# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""A task on the project board, opened: straight on to where it is carried out.

The task's document when it has one, else the form that creates it, filled in for this job
and task - `tasks.open_task` decides, as it does for the desk's Task button. The page itself
is shown for a payment task, which is confirmed here (api/payment_tasks), for the Design
Freeze, settled here (api/design_freeze), and when there is nowhere to go.
"""

from urllib.parse import urlencode

import frappe

from a3_sola.api import design_freeze, dispatch_task, partner_scope, payment_tasks, serial_entry, serials_task, supplier_bill, tasks
from a3_sola.www.a3solaportal import fill_shell, require_login
from a3_sola.www.a3solaportal.collections import SLUG_OF_DOCTYPE, record_route

no_cache = 1

#: ERPNext forms with item tables the portal's create form cannot fill. The portal never
#: sends anyone to the desk, so the task says where it is made instead.
NOT_CREATED_HERE = {"Purchase Order", "Delivery Note"}


def get_context(context):
	name = (frappe.form_dict.get("name") or "").strip()
	code = (frappe.form_dict.get("task") or "").strip()
	project = record_route("projects", name)
	require_login(f"{project}/tasks/{code}")
	if not partner_scope.may_open_task(name, code):
		frappe.throw(frappe._("This task is not yours to open."), frappe.PermissionError)
	# A completed task done on this page: an admin or manager may reopen it (api/tasks).
	context.reopen = tasks.reopen_offer(name, code)
	if payment_tasks.is_payment_task(code):
		return _payment(context, name, code, project)
	if design_freeze.is_design_task(code):
		return _design(context, name, code, project)
	if dispatch_task.is_dispatch_task(code):
		return _dispatch(context, name, code, project)
	if serials_task.is_serials_task(code):
		return _serials(context, name, code, project)
	if supplier_bill.is_supplier_bill_task(code):
		return _supplier_bill(context, name, code, project)
	if serial_entry.is_serial_entry_task(code):
		return _serial_entry(context, name, code, project)
	try:
		target = tasks.open_task(name, code, create_draft=0)
	except frappe.ValidationError as e:
		return _nowhere(context, name, project, frappe.utils.strip_html(str(e)))

	url = task_target(name, code, target)
	if not url and target.get("doctype"):
		return _nowhere(context, name, project, frappe._(
			"This task's {0} is not made in the portal. Ask your office to make it; the task updates when it is.").format(
			frappe._(target["doctype"])))
	frappe.local.flags.redirect_location = url or project
	raise frappe.Redirect(302)


def task_target(installation, code, target):
	"""The portal URL a task opens at, from what `open_task` returned, or None for nothing to
	open in the portal. Never the ERPNext desk."""
	doctype, docname, options = target.get("doctype"), target.get("name"), target.get("route_options")
	if target.get("url"):
		return target["url"]  # a task done on its own page (payment, design freeze, dispatch, serials)
	if docname:
		return record_route(SLUG_OF_DOCTYPE[doctype], docname) if doctype in SLUG_OF_DOCTYPE else None
	if not options:
		return None
	if doctype in SLUG_OF_DOCTYPE and doctype not in NOT_CREATED_HERE:
		query = {"source_dt": "Solar Installation", "source": installation, "task": code}
		return f"/a3solaportal/{SLUG_OF_DOCTYPE[doctype]}/new?{urlencode(query)}"
	return None


def _payment(context, name, code, project):
	"""A payment task's own page: was it received, its receipt, and Accounts' confirmation."""
	context.payment = payment_tasks.state(name, code)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.payment["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.payment["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _design(context, name, code, project):
	"""A design freeze page (Solar or Structural): the job's quotations, site survey, and the
	task's own BOM and documents."""
	context.design = design_freeze.state(name, code)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.design["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.design["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _dispatch(context, name, code, project):
	"""The Material Dispatch page: what goes, from the godown to the site, and its record."""
	context.dispatch = dispatch_task.state(name)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.dispatch["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.dispatch["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _supplier_bill(context, name, code, project):
	"""The Supplier Invoice page: the supplier's bill read from its PDF, checked, entered as a
	Purchase Invoice on the job (api/supplier_bill)."""
	context.supplier_bill = supplier_bill.state(name)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.supplier_bill["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.supplier_bill["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _serial_entry(context, name, code, project):
	"""The Enter Serial Numbers page: the job's serial register, from the supplier's bill, a
	photo of the labels, or typed (api/serial_entry)."""
	context.serial_entry = serial_entry.state(name)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.serial_entry["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.serial_entry["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context


def _nowhere(context, name, project, message):
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title="Task",
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": "Task"},
		],
	)
	context.message = message
	context.project_route = project
	return context


def _serials(context, name, code, project):
	"""The Serials to Electrical Contractor page: the serials, the completion report data, sent."""
	context.serials_page = serials_task.state(name)
	fill_shell(
		context,
		active_route="/a3solaportal/projects",
		page_title=context.serials_page["task"]["name"],
		crumbs=[
			{"label": "Home", "href": "/a3solaportal/dashboard"},
			{"label": "Project", "href": "/a3solaportal/projects"},
			{"label": name, "href": project},
			{"label": context.serials_page["task"]["name"]},
		],
	)
	context.installation = name
	context.task_code = code
	context.project_route = project
	context.csrf_token = frappe.sessions.get_csrf_token()
	return context
