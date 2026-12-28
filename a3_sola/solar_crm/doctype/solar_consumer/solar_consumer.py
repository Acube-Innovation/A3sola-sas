# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The electricity connection, not the person.

One Customer may hold several connections, so this is a separate document linked to
Customer rather than fields on Customer.
"""

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from a3_sola.api.naming import set_name
from a3_sola.api import districts, kyc, record_links
from a3_sola.api.permissions import assert_same_company

IFSC_PATTERN = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
PIN_PATTERN = re.compile(r"^[1-9][0-9]{5}$")

#: The parts of an address, each held twice on the consumer: `site_<part>` and `permanent_<part>`.
ADDRESS_PREFIXES = ("site", "permanent")
ADDRESS_PARTS = ("address_line1", "address_line2", "city", "district", "state", "pincode")

LINKS = (
	("customer", "Customer"),
	("discom", "DISCOM"),
	("discom_section", "DISCOM Section"),
	("roof_type", "Roof Type"),
)


class SolarConsumer(Document):
	def autoname(self):
		set_name(self, "consumer_series_prefix", ".YYYY.-.#####", fallback="SOL-CON")

	def _validate_links(self):
		# Frappe checks links before any hook runs, so a district given as "KOTTAYAM" (an
		# Aadhaar card, a bill, a typed value) becomes "Kottayam, Kerala" here, not in validate.
		districts.tidy(self, [(f"{prefix}_district", f"{prefix}_state") for prefix in ADDRESS_PREFIXES])
		super()._validate_links()

	def validate(self):
		self.ensure_lead()
		self.kyc_rows_from_lead()
		record_links.fill_consumer(self)
		self.set_addresses()
		self.coordinates_from_location()
		kyc.stamp(self)
		assert_same_company(self, LINKS)
		self.validate_consumer_number_unique()
		self.compute_annual_consumption()
		self.compose_gps()
		self.fill_discom_id()
		self.validate_bank_details()
		self.keep_dealer_for_partner()

	def keep_dealer_for_partner(self):
		"""Staff choose a customer's dealer; a dealer cannot hand a customer to another one. His
		new customer is his (partner_scope.stamp_dealer), and one he has keeps its dealer."""
		from a3_sola.api.partner_scope import partner_kinds

		if "dealer" not in partner_kinds():
			return
		before = None if self.is_new() else frappe.db.get_value("Solar Consumer", self.name, "dealer")
		if self.dealer != before and self.dealer != frappe.session.user:
			self.dealer = frappe.session.user if self.is_new() else before

	def on_update(self):
		self.ensure_address_record()
		record_links.consumer_saved(self)
		self.sync_lead()
		self.sync_salutation()
		self.sync_name()

	def sync_name(self):
		"""The customer's name is the ERPNext Customer's too - the quotation and sales order read
		it from there - checked on every save, so one left behind by an earlier rename is put
		right too. A rename also reaches the open records that show it: a draft survey,
		eligibility check, proposal, quotation, sales order or loan application, and the
		projects. A submitted quotation or order keeps the name it was issued in."""
		name = (self.consumer_name or "").strip()
		if not name:
			return
		if self.customer and frappe.db.exists("Customer", self.customer) \
				and frappe.db.get_value("Customer", self.customer, "customer_name") != name:
			frappe.db.set_value("Customer", self.customer, "customer_name", name)
		if not self.has_value_changed("consumer_name"):
			return
		drafts = [("Site Survey", "customer_name", {"solar_consumer": self.name}),
			("Subsidy Eligibility Check", "consumer_name", {"solar_consumer": self.name}),
			("Solar Proposal", "customer_name", {"solar_consumer": self.name}),
			("Quotation", "customer_name", {"solar_consumer": self.name}),
			("Loan Application", "consumer_name", {"solar_consumer": self.name})]
		if self.customer:
			drafts.append(("Sales Order", "customer_name", {"customer": self.customer}))
		for doctype, field, filters in drafts:
			for row in frappe.get_all(doctype, filters={**filters, "docstatus": 0}, fields=["name", "title"]
					if frappe.get_meta(doctype).has_field("title") else ["name"]):
				values = {field: name}
				# ERPNext titles a quotation or order by its customer's name.
				if row.get("title") is not None:
					values["title"] = name
				frappe.db.set_value(doctype, row.name, values, update_modified=False)
		for inst in frappe.get_all("Solar Installation", filters={"solar_consumer": self.name, "docstatus": ["<", 2]}, pluck="name"):
			frappe.db.set_value("Solar Installation", inst, "consumer_name", name, update_modified=False)

	def sync_salutation(self):
		"""The salutation set or changed here is the ERPNext Customer's too - the quotation and
		sales order read it from there - and the open records that show it: a draft survey,
		eligibility check or proposal, and the projects."""
		if not self.has_value_changed("salutation"):
			return
		value = self.salutation or None
		if self.customer and frappe.db.exists("Customer", self.customer):
			frappe.db.set_value("Customer", self.customer, "salutation", value, update_modified=False)
		drafts = {doctype: {"solar_consumer": self.name} for doctype in
			("Site Survey", "Subsidy Eligibility Check", "Solar Proposal", "Quotation")}
		if self.customer:
			drafts["Sales Order"] = {"customer": self.customer}
		for doctype, filters in drafts.items():
			for name in frappe.get_all(doctype, filters={**filters, "docstatus": 0}, pluck="name"):
				frappe.db.set_value(doctype, name, "salutation", value, update_modified=False)
		for name in frappe.get_all("Solar Installation", filters={"solar_consumer": self.name, "docstatus": ["<", 2]}, pluck="name"):
			frappe.db.set_value("Solar Installation", name, "salutation", value, update_modified=False)

	def sync_lead(self):
		"""The lead shows what the customer holds: the details its documents give - the name,
		the consumer number, the DISCOM and section, the connection, the place - read from the
		KSEB bill or the Aadhaar card, or corrected since, are copied to the customer's lead
		when they differ, so both say the same."""
		if not self.lead or not frappe.db.exists("Lead", self.lead):
			return
		meta = frappe.get_meta("Lead")
		lead = frappe.get_doc("Lead", self.lead)
		changed = False
		for lead_field in LEAD_SYNCED:
			value = self.get(LEAD_FROM_CUSTOMER[lead_field])
			if not value or (lead_field != "lead_name" and not meta.get_field(lead_field)) or lead.get(lead_field) == value:
				continue
			# A lead kept as first and last name has its name rebuilt from them and the
			# salutation, so it would read "Mr Shiju"; only a one-field name takes it.
			if lead_field == "salutation" and lead.first_name:
				continue
			if lead_field == "lead_name":
				from a3_sola.api.leads import _set_full_name

				_set_full_name(lead, value)
			else:
				lead.set(lead_field, value)
			changed = True
		if not changed:
			return
		try:
			lead.flags.ignore_permissions = True
			lead.save()
		except Exception:
			# The customer is saved all the same; why the lead was not is logged.
			frappe.clear_last_message()
			frappe.log_error(title=_("Lead {0} not updated from customer {1}").format(self.lead, self.name))

	def after_insert(self):
		# Every customer is an ERPNext Customer from the start - its name, its category's type
		# and group, its mobile and email, its installation address - not only once quoted.
		ensure_customer(self)
		self.copy_lead_files()

	def kyc_rows_from_lead(self):
		"""A customer made from its lead holds the lead's KYC papers as its own rows."""
		from a3_sola.api import portal_attachments

		portal_attachments.kyc_rows_from_lead(self)

	def copy_lead_files(self):
		"""Whatever is attached to the lead - the KSEB bill, the Aadhaar, the PAN, any other file -
		is attached to the customer made from it, with the type it was filed as."""
		if not self.lead:
			return
		from a3_sola.api import portal_attachments

		if portal_attachments.copy_lead_files(self.name, self.lead):
			kyc.refresh(self.name)

	def ensure_lead(self):
		"""Every customer hangs off a lead - its installation is opened from it - but the lead
		is not asked for. A customer entered without one is given one: an open lead of the
		same company with the same mobile or email, else a new lead from the customer's own
		details."""
		if self.lead:
			return
		self.lead = open_lead_of(self) or make_lead_for(self)

	def set_addresses(self):
		"""The permanent address - where the customer lives, read from the Aadhaar card - is
		typed on the consumer part by part, and the installation site is the same place unless
		the consumer says it is not; then the site is typed too. Neither is required: a
		customer is saved without them, and they are filled in when known.

		Each is also kept whole (`installation_site_address`, `permanent_address`), one part
		to a line, which is what documents print.
		"""
		record_chosen = False
		if self.installation_address and not self.site_address_line1:
			# Given an Address record instead (the desk, the starter data): its parts.
			for part, value in address_parts(self.installation_address).items():
				if value and not self.get(f"site_{part}"):
					self.set(f"site_{part}", value)
		elif self.installation_address and not self.is_new() and self.has_value_changed("installation_address"):
			# Another of the customer's addresses chosen as the installation address: its parts.
			for part, value in address_parts(self.installation_address).items():
				self.set(f"site_{part}", value)
			record_chosen = True
		if self.permanent_address_same != "No":
			self.permanent_address_same = "Yes"
			# The site is the permanent address. Only where the customer has no permanent address
			# yet (a customer just made from its lead, or from an Address record), or another
			# Address record was just chosen as the site, is it the other way round.
			from_site = record_chosen or not self.has_permanent_address()
			source, target = ("site", "permanent") if from_site else ("permanent", "site")
			self.validate_address_parts(source)
			for part in ADDRESS_PARTS:
				self.set(f"{target}_{part}", self.get(f"{source}_{part}"))
			if not from_site and self.installation_address and not self.record_matches_site():
				# The site moved with the permanent address: its Address record is made again from
				# it (ensure_address_record), not left saying the old one.
				self.installation_address = None
				self.permanent_address_record = None
			self.permanent_address_record = self.installation_address or self.get("permanent_address_record")
		else:
			for prefix in ADDRESS_PREFIXES:
				self.validate_address_parts(prefix)
		self.installation_site_address = self.compose_address("site")
		self.permanent_address = self.compose_address("permanent")

	def has_permanent_address(self):
		# Not the state alone: it is Kerala by default.
		return any(self.get(f"permanent_{part}") for part in ADDRESS_PARTS if part != "state")

	def record_matches_site(self):
		"""Whether the installation Address record says what the site's parts say."""
		parts = address_parts(self.installation_address)
		return all((parts.get(part) or "") == (self.get(f"site_{part}") or "") for part in ("address_line1", "city", "pincode"))

	def ensure_address_record(self):
		"""The installation site as one of the customer's Address records, made from the parts
		typed here when the customer has none chosen - so the address dropdowns offer it, and it
		is selected. Linked to the customer, its lead and this record."""
		if self.installation_address or not (self.site_address_line1 and self.site_city):
			return
		district = frappe.db.get_value("Indian District", self.site_district, "district_name") if self.site_district else None
		links = [{"link_doctype": doctype, "link_name": name} for doctype, name in (
			("Customer", self.get("customer")), ("Lead", self.get("lead")), ("Solar Consumer", self.name)) if name]
		address = frappe.get_doc({
			"doctype": "Address", "address_title": self.consumer_name or self.name, "address_type": "Billing",
			"address_line1": self.site_address_line1, "address_line2": self.site_address_line2 or None,
			"city": self.site_city, "county": district, "state": self.site_state or None, "pincode": self.site_pincode or None,
			"country": "India", "gst_category": "Unregistered", "links": links,
		})
		address.flags.ignore_permissions = True
		address.insert()
		self.db_set("installation_address", address.name, update_modified=False)
		if self.permanent_address_same != "No" and not self.get("permanent_address_record"):
			self.db_set("permanent_address_record", address.name, update_modified=False)

	def validate_address_parts(self, prefix):
		label = _("Installation site") if prefix == "site" else _("Permanent address")
		pincode = (self.get(f"{prefix}_pincode") or "").strip()
		if pincode:
			if not PIN_PATTERN.match(pincode):
				frappe.throw(_("{0}: PIN code {1} is not valid. Expected six digits.").format(label, frappe.bold(pincode)))
			self.set(f"{prefix}_pincode", pincode)
		district, state = self.get(f"{prefix}_district"), self.get(f"{prefix}_state")
		if district:
			district_state = frappe.db.get_value("Indian District", district, "state")
			if not state:
				self.set(f"{prefix}_state", district_state)
			elif district_state and district_state != state:
				frappe.throw(_("{0}: district {1} is not in {2}.").format(label, frappe.bold(district), frappe.bold(state)))

	def compose_address(self, prefix):
		"""The address one part to a line: house, street, place, then district, state and PIN.
		None while only the state (Kerala, its default) is there: that is no address yet."""
		if not any(self.get(f"{prefix}_{part}") for part in ADDRESS_PARTS if part != "state"):
			return None
		district = self.get(f"{prefix}_district")
		district_name = frappe.db.get_value("Indian District", district, "district_name") if district else None
		last = ", ".join(p for p in (district_name, self.get(f"{prefix}_state")) if p)
		pincode = self.get(f"{prefix}_pincode")
		if pincode:
			last = f"{last} - {pincode}" if last else pincode
		lines = [self.get(f"{prefix}_address_line1"), self.get(f"{prefix}_address_line2"), self.get(f"{prefix}_city"), last]
		return ",\n".join(str(p).strip() for p in lines if p and str(p).strip()) or None

	def validate_consumer_number_unique(self):
		"""A consumer number is unique per DISCOM within one company: each tenant keeps its own
		customers. Point at the existing record, don't just refuse."""
		if not (self.consumer_number and self.discom):
			return
		existing = frappe.db.get_value(
			"Solar Consumer",
			{"consumer_number": self.consumer_number, "discom": self.discom, "company": self.company, "name": ["!=", self.name]},
			["name", "consumer_name"],
			as_dict=True,
		)
		if existing:
			frappe.throw(
				_("Consumer number {0} on {1} already exists as {2} ({3}).").format(
					frappe.bold(self.consumer_number),
					self.discom,
					frappe.utils.get_link_to_form("Solar Consumer", existing.name),
					existing.consumer_name,
				),
				title=_("Duplicate Consumer Number"),
			)

	def compute_annual_consumption(self):
		cycles = 12 if self.billing_frequency == "Monthly" else 6
		self.annual_consumption_units = flt(self.avg_consumption_units) * cycles

	def coordinates_from_location(self):
		"""The site's latitude and longitude are where its Google Maps link points, when the
		link says (api/maps_link). Read when the link is given or changed; a link to a place by
		name alone leaves them as typed. Without a link, the coordinates make one (kyc.stamp)."""
		if not self.google_location_url or not self.has_value_changed("google_location_url"):
			return
		from a3_sola.api.maps_link import coordinates

		found = coordinates(self.google_location_url)
		if found:
			self.latitude, self.longitude = found

	def compose_gps(self):
		if self.latitude and self.longitude:
			self.gps_coordinates = f"{flt(self.latitude, 6)}, {flt(self.longitude, 6)}"
		else:
			self.gps_coordinates = None

	def fill_discom_id(self):
		"""The DISCOM ID is the section office's code - "Chalakudy - 5661" is 5661. Taken from
		the section while blank, and moved with it when the section changes; one typed in
		by hand that is not the old section's code stays."""
		code = frappe.db.get_value("DISCOM Section", self.discom_section, "section_code") if self.discom_section else None
		if not code:
			return
		before = self.get_doc_before_save()
		old = (
			frappe.db.get_value("DISCOM Section", before.discom_section, "section_code")
			if before and before.discom_section else None
		)
		if not self.discom_id or self.discom_id == old:
			self.discom_id = code

	def validate_bank_details(self):
		"""The DBT and the 80% registration refund both land in this account.

		A wrong IFSC is a failed transfer discovered weeks later, and a name mismatch is
		the single most common reason a DBT bounces — so warn, loudly, but do not block:
		the account is often supplied after the survey.
		"""
		# The account is usually in the consumer's own name; a different holder is typed over it.
		if not (self.bank_account_holder_name or "").strip():
			self.bank_account_holder_name = self.consumer_name
		if self.bank_ifsc_code:
			self.bank_ifsc_code = self.bank_ifsc_code.strip().upper()
			if not IFSC_PATTERN.match(self.bank_ifsc_code):
				frappe.throw(
					_("IFSC code {0} is not valid. Expected four letters, a zero, then six alphanumerics.").format(
						frappe.bold(self.bank_ifsc_code)
					)
				)
		if (
			self.bank_account_holder_name
			and self.consumer_name
			and self.bank_account_holder_name.strip().lower() != self.consumer_name.strip().lower()
		):
			frappe.msgprint(
				_("Bank account holder {0} differs from the customer name {1}. A mismatch is the most common cause of a failed Direct Benefit Transfer — confirm it is intended.").format(
					frappe.bold(self.bank_account_holder_name), frappe.bold(self.consumer_name)
				),
				title=_("Check Bank Details"),
				indicator="orange",
			)
		# Whoever ticks Verified verified them, unless another name is chosen; untick it and
		# nobody has.
		if cint(self.bank_details_verified):
			self.bank_details_verified_by = self.bank_details_verified_by or frappe.session.user
		else:
			self.bank_details_verified_by = None

	def set_status(self, status):
		"""Status advances through the sales journey and is never set by hand."""
		order = ["New", "Surveyed", "Designed", "Proposed", "Quoted", "Converted"]
		if status == "Dropped" or self.status == "Dropped":
			pass
		elif self.status in order and status in order and order.index(status) < order.index(self.status):
			# never walk the status backwards on a re-submit
			return
		self.db_set("status", status, update_modified=False)


def open_lead_of(doc):
	"""A lead of the customer's company with its mobile (the lead's number given, else the
	customer's) or email that no customer has yet."""
	for field, lead_field in (("lead_mobile_no", "mobile_no"), ("mobile_no", "mobile_no"), ("email_id", "email_id")):
		value = (doc.get(field) or "").strip()
		if not value:
			continue
		name = frappe.db.get_value(
			"Lead", {lead_field: value, "company": doc.company, "solar_consumer": ["is", "not set"]}, "name"
		)
		if name:
			return name
	return None


#: The lead's field for each customer field it is made from.
LEAD_FROM_CUSTOMER = {
	"salutation": "salutation", "lead_name": "consumer_name", "company": "company", "mobile_no": "mobile_no", "email_id": "email_id",
	"consumer_category": "consumer_category", "discom": "discom", "discom_section": "discom_section",
	"consumer_number": "consumer_number", "connection_type": "connection_type", "roof_type": "roof_type",
	"city": "site_city", "state": "site_state", "district": "site_district",
	"approx_capacity_kw": "approx_capacity_kw", "loan_required": "loan_required",
}


#: The lead's fields kept the same as the customer's on every save (sync_lead): the details its
#: documents give, and what the customer asked for - the size, and the loan the quotation
#: and the project read from the lead.
LEAD_SYNCED = ("lead_name", "salutation", "consumer_number", "discom", "discom_section", "connection_type", "state", "district",
	"approx_capacity_kw", "loan_required")


def make_lead_for(doc):
	"""A new lead made from a customer entered without one, so the job has its enquiry."""
	meta = frappe.get_meta("Lead")
	values = {
		lead_field: doc.get(field) for lead_field, field in LEAD_FROM_CUSTOMER.items()
		if doc.get(field) and (lead_field == "lead_name" or meta.get_field(lead_field))
	}
	# The enquiry's own number, when one was given apart from the customer's.
	if doc.get("lead_mobile_no"):
		values["mobile_no"] = doc.lead_mobile_no
	# ERPNext refuses a second lead with an email another lead already has.
	if values.get("email_id") and frappe.db.exists("Lead", {"email_id": values["email_id"]}):
		values.pop("email_id")
	lead = frappe.get_doc({"doctype": "Lead", **values})
	lead.flags.ignore_permissions = True
	lead.insert()
	return lead.name


def address_parts(address):
	"""An ERPNext Address as the consumer's address parts, {part: value}. Its county, else
	its city, is taken as the district when the state has a district of that name."""
	row = frappe.db.get_value(
		"Address", address, ["address_line1", "address_line2", "city", "county", "state", "pincode"], as_dict=True
	)
	if not row:
		return {}
	state = row.state if row.state and frappe.db.exists("Indian State", row.state) else None
	district = None
	for place in (row.county, row.city):
		name = place and state and f"{place}, {state}"
		if name and frappe.db.exists("Indian District", name):
			district = name
			break
	return {"address_line1": row.address_line1, "address_line2": row.address_line2, "city": row.city,
		"district": district, "state": state, "pincode": (row.pincode or "").replace(" ", "") or None}


# ------------------------------------------------------------------ the ERPNext Customer
#: The Customer Group a consumer's category lands in.
CUSTOMER_GROUP = {"Residential": "Individual", "Group Housing": "Individual", "Commercial": "Commercial",
	"Industrial": "Commercial", "Government": "Government"}


def ensure_customer(consumer):
	"""The consumer's ERPNext Customer, made the first time it is needed, and linked.

	A consumer becomes a customer when they are quoted - a quotation is raised to a Customer,
	not a Lead. A Customer already made from the consumer's lead is linked rather than
	duplicated; otherwise one is made in the consumer's name, with their mobile and email
	(ERPNext makes the primary contact from them), their category's group, and the
	installation address linked to it. Returns the Customer's name.
	"""
	doc = frappe.get_doc("Solar Consumer", consumer) if isinstance(consumer, str) else consumer
	if doc.customer and frappe.db.exists("Customer", doc.customer):
		return doc.customer
	name = frappe.db.get_value("Customer", {"lead_name": doc.lead}, "name") if doc.lead else None
	if not name:
		individual = (doc.consumer_category or "Residential") in ("Residential", "Group Housing")
		group = CUSTOMER_GROUP.get(doc.consumer_category or "Residential", "Individual")
		customer = frappe.get_doc({
			"doctype": "Customer",
			"customer_name": doc.consumer_name,
			"salutation": doc.get("salutation") or None,
			"customer_type": "Individual" if individual else "Company",
			"customer_group": group if frappe.db.exists("Customer Group", group)
				else frappe.db.get_single_value("Selling Settings", "customer_group") or "All Customer Groups",
			"territory": "India" if frappe.db.exists("Territory", "India")
				else frappe.db.get_single_value("Selling Settings", "territory") or "All Territories",
			"gst_category": "Unregistered",
			"lead_name": doc.lead or None,
			"mobile_no": doc.mobile_no or None,
			"email_id": doc.email_id or None,
		})
		customer.flags.ignore_permissions = True
		customer.insert()
		name = customer.name
	# The installation address is the customer's address too.
	if doc.installation_address and not frappe.db.exists("Dynamic Link", {"parenttype": "Address",
			"parent": doc.installation_address, "link_doctype": "Customer", "link_name": name}):
		address = frappe.get_doc("Address", doc.installation_address)
		address.append("links", {"link_doctype": "Customer", "link_name": name})
		address.flags.ignore_permissions = True
		address.save()
	doc.db_set("customer", name)
	return name


@frappe.whitelist()
def make_customer(solar_consumer):
	"""Convert the consumer to an ERPNext Customer (or link the one already made from its
	lead), from the consumer's desk form or portal page."""
	doc = frappe.get_doc("Solar Consumer", solar_consumer)
	doc.check_permission("write")
	frappe.has_permission("Customer", "create", throw=True)
	customer = ensure_customer(doc)
	return {"customer": customer, "customer_name": frappe.db.get_value("Customer", customer, "customer_name"),
		"route": "/app/customer/" + frappe.utils.quote(customer)}


# ------------------------------------------------------- the customer's own addresses
def _linked(doc, parenttype):
	"""The Addresses (or Contacts) of this customer: linked to its Customer, its lead or the
	record itself."""
	targets = [(dt, name) for dt, name in (("Customer", doc.get("customer")), ("Lead", doc.get("lead")),
		("Solar Consumer", doc.get("name"))) if name]
	names = []
	for doctype, name in targets:
		for parent in frappe.get_all("Dynamic Link", filters={"parenttype": parenttype, "link_doctype": doctype,
				"link_name": name}, pluck="parent"):
			if parent not in names:
				names.append(parent)
	return names


def address_line(address):
	"""An Address in full on one line: house, street, place, district, state - PIN."""
	row = frappe.db.get_value("Address", address, ["address_line1", "address_line2", "city", "county", "state", "pincode"],
		as_dict=True) if address else None
	if not row:
		return address or ""
	place = ", ".join(str(p).strip(" ,") for p in (row.address_line1, row.address_line2, row.city, row.county, row.state)
		if p and str(p).strip(" ,"))
	return f"{place} - {row.pincode}" if row.pincode else place


def address_choices(doc):
	"""The installation and permanent address dropdowns: only the customer's own addresses,
	each in full - the installation address first, so a blank field starts on it."""
	names = _linked(doc, "Address")
	first = doc.get("installation_address")
	if first and first in names:
		names.remove(first)
		names.insert(0, first)
	elif first and frappe.db.exists("Address", first):
		names.insert(0, first)
	return [{"value": n, "label": address_line(n)} for n in names]


def contact_choices(doc):
	"""The Contact dropdown: only the customer's own contacts, by name and mobile."""
	out = []
	for name in _linked(doc, "Contact"):
		row = frappe.db.get_value("Contact", name, ["first_name", "last_name", "mobile_no", "phone"], as_dict=True)
		if not row:
			continue
		person = " ".join(p for p in (row.first_name, row.last_name) if p) or name
		number = row.mobile_no or row.phone
		out.append({"value": name, "label": f"{person} · {number}" if number else person})
	return out
