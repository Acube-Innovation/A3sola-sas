# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Customers, suppliers, contacts, addresses, campaigns and letter heads belong to a company.

ERPNext keeps these shared by every company on the site. With one company per tenant
that let a new customer list every other customer's clients - names, phone numbers, home
addresses. So a3 sola stamps each one with the company it belongs to, and the permission
layer filters them like any other company-scoped record (registry/platform.py), strictly:
a record with no company is shown to no tenant at all.

The company is found from what the record is attached to, in order of how sure that is:
the record it links to, the user it belongs to, the user creating it, the site's default.
"""

import frappe

PARTY_DOCTYPES = ("Customer", "Supplier", "Contact", "Address", "Campaign", "Letter Head")


def stamp(doc, method=None):
	"""before_insert / before_validate: fill the company if it is empty. Never overwrite a
	saved record's company.

	A new record is the exception. Frappe pre-fills a new record's Company link with the
	creating user's default company, so a contact or address made by Acube's admin for a
	tenant - the contact Frappe makes for a new tenant admin, an address keyed in through
	the API - arrives stamped with Acube's own company. Where the record itself says whose
	it is (what it links to, the user it is for), that wins over the pre-filled default.
	"""
	if doc.get("company"):
		if doc.is_new():
			company = _own_company(doc)
			if company and company != doc.company:
				doc.company = company
		return
	company = company_for(doc)
	if company:
		doc.company = company


def company_for(doc):
	return _own_company(doc) or _user_company(frappe.session.user) or _default_company()


def _own_company(doc):
	"""The company the record itself names: its links, its user, its lead. None when it
	names none, and the creator's company is all there is to go on."""
	if doc.doctype in ("Contact", "Address"):
		for link in doc.get("links") or []:
			company = _company_of(link.link_doctype, link.link_name)
			if company:
				return company
		if doc.doctype == "Contact" and doc.get("user"):
			company = _user_company(doc.user)
			if company:
				return company
	elif doc.doctype == "Customer" and doc.get("lead_name"):
		company = _company_of("Lead", doc.lead_name)
		if company:
			return company
	elif doc.doctype == "Letter Head" and not doc.is_new():
		return _letter_head_company("Letter Head", doc.name)
	return None


def claim_letter_head(doc, method=None):
	"""Company on_update: the letter head a company prints on is that company's.

	A letter head is often made before the company is pointed at it - by Acube's admin, for a
	tenant - and so is stamped with whoever made it. Naming it the company's default settles it.
	"""
	head = doc.get("default_letter_head")
	if head and frappe.db.exists("Letter Head", head) and frappe.db.get_value("Letter Head", head, "company") != doc.name:
		frappe.db.set_value("Letter Head", head, "company", doc.name, update_modified=False)


def _company_of(doctype, name):
	if not doctype or not name:
		return None
	if doctype == "Company":
		return name
	if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).has_field("company"):
		return None
	return frappe.db.get_value(doctype, name, "company")


def _user_company(user):
	"""The company a user works in: the one they switched to, their tenant's, else the one
	they are confined to."""
	if not user or user in ("Administrator", "Guest"):
		return None
	tenant, active = frappe.db.get_value("User", user, ["a3_sola_tenant", "a3_sola_active_company"]) or (None, None)
	# A login that works in several companies (Company Membership) works in one at a time.
	if active:
		return active
	if tenant:
		company = frappe.db.get_value("Tenant", tenant, "company")
		if company:
			return company
	from a3_sola.api.permissions import get_permitted_companies

	companies = get_permitted_companies(user)
	default = frappe.defaults.get_user_default("Company", user=user)
	if default and (companies is None or default in companies):
		return default
	return companies[0] if companies else None


def _default_company():
	from a3_sola.setup.install import default_company

	return default_company()


# ------------------------------------------------------------------ existing records
def backfill():
	"""Stamp every existing record that has no company. Safe to run again.

	Customers and suppliers first, from the business done with them; then contacts and
	addresses from the customer, supplier, lead or company they are attached to.
	"""
	default = _default_company()
	counts = {}
	counts["Customer"] = _fill("Customer", default, _customer_company)
	counts["Supplier"] = _fill("Supplier", default, _supplier_company)
	counts["Contact"] = _fill("Contact", default, _linked_company)
	counts["Address"] = _fill("Address", default, _linked_company)
	counts["Campaign"] = _fill("Campaign", default, _campaign_company)
	counts["Letter Head"] = _fill("Letter Head", default, _letter_head_company)
	return counts


def _fill(doctype, default, resolve):
	names = frappe.get_all(
		doctype, filters=[["company", "is", "not set"]], pluck="name", limit_page_length=0
	)
	for name in names:
		company = resolve(doctype, name) or default
		if company:
			frappe.db.set_value(doctype, name, "company", company, update_modified=False)
	return len(names)


def _customer_company(doctype, name):
	lead = frappe.db.get_value("Customer", name, "lead_name")
	company = _company_of("Lead", lead)
	if company:
		return company
	for source, field in (
		("Solar Consumer", "customer"),
		("Sales Invoice", "customer"),
		("Sales Order", "customer"),
		("Quotation", "party_name"),
	):
		if not frappe.db.exists("DocType", source):
			continue
		company = frappe.db.get_value(source, {field: name}, "company", order_by="creation desc")
		if company:
			return company
	return None


def _campaign_company(doctype, name):
	"""The company whose leads came from it."""
	return frappe.db.get_value("Lead", {"campaign_name": name, "company": ["is", "set"]}, "company",
		order_by="creation desc")


def _letter_head_company(doctype, name):
	"""The company that prints on it by default."""
	return frappe.db.get_value("Company", {"default_letter_head": name}, "name")


def _supplier_company(doctype, name):
	for source in ("Purchase Invoice", "Purchase Order", "Purchase Receipt"):
		company = frappe.db.get_value(source, {"supplier": name}, "company", order_by="creation desc")
		if company:
			return company
	return None


def _linked_company(doctype, name):
	links = frappe.get_all(
		"Dynamic Link",
		filters={"parenttype": doctype, "parent": name},
		fields=["link_doctype", "link_name"],
		order_by="idx asc",
	)
	for link in links:
		company = _company_of(link.link_doctype, link.link_name)
		if company:
			return company
	if doctype == "Contact":
		return _user_company(frappe.db.get_value("Contact", name, "user"))
	return None


# ------------------------------------------------------------------ users
def user_query_conditions(user=None, **kwargs):
	"""A tenant's user sees the users of their own tenant, and nobody else's staff."""
	user = user or frappe.session.user
	tenant = _tenant_of(user)
	if not tenant:
		return ""
	return (
		f"(`tabUser`.`a3_sola_tenant` = {frappe.db.escape(tenant)} "
		f"or `tabUser`.`name` = {frappe.db.escape(user)})"
	)


def user_has_permission(doc=None, ptype=None, user=None, **kwargs):
	if doc is None:
		return None
	user = user or frappe.session.user
	tenant = _tenant_of(user)
	if not tenant or doc.name == user:
		return None
	if doc.get("a3_sola_tenant") != tenant:
		return False
	return None


def _tenant_of(user):
	if not user or user in ("Administrator", "Guest"):
		return None
	return frappe.db.get_value("User", user, "a3_sola_tenant")
