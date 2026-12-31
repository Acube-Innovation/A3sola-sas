# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The proposal register the client keeps in a spreadsheet today.

Their existing numbering survives the migration, because their WhatsApp history and their
bank correspondence already reference it: a running sequence per financial year with the
prefix RENC-PROP, and a generated file name built from sequence, series, date, capacity
and customer name.

A lead has exactly one proposal. Re-quoting does not raise a second document - it opens a
new version inside this one, because the customer experiences it as the same offer changing
rather than as two offers. Each version carries what was quoted, the PDF that went out, how
and when it was sent, and what the customer said back. The header mirrors the newest version
so a list or a report reads the current state without walking the table.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, get_datetime, getdate, now_datetime

from a3_sola.api.permissions import assert_same_company
from a3_sola.api.settings import get_settings, get_value

#: What `record_dispatch` accepts. Mirrors the Select on Solar Proposal Version, because a
#: whitelisted endpoint must never write a value the field itself does not offer.
DISPATCH_CHANNELS = ("WhatsApp", "Email", "Printed", "Hand Delivered")

#: What `record_response` accepts. The opening state is set by `_open_version` alone.
CLIENT_OUTCOMES = ("Accepted", "Revision Requested", "Rejected", "Lost")

LINKS = (
	("lead", "Lead"),
	("solar_consumer", "Solar Consumer"),
	("solar_design_estimate", "Solar Design Estimate"),
)


class SolarProposal(Document):
	def autoname(self):
		"""Allocate the next sequence for the company and financial year, under a lock.

		Two things are going on, and they pull in different directions.

		**The sequence is per company**, because that is what the client references in their
		WhatsApp history and their bank correspondence, and because a tenant whose numbers
		skipped from 4 to 17 would be reading another tenant's activity out of the gaps.

		**The name must be unique across the site**, because it is a primary key. Those two
		facts collide the moment a second company exists: both allocate sequence 1 for the
		same year, both derive `RENC-PROP-26-27-0001`, and the second one fails to save.
		That is why the company abbreviation is in the name - the same suffix ERPNext puts
		on every account, warehouse and cost centre, for the same reason.

		The row lock covers the allocation itself: a max()+1 read races, and two salespeople
		generating at the same moment would otherwise take the same number.
		"""
		self.set_fiscal_year()
		prefix = series_prefix(self.company)
		fmt = get_value("proposal_fiscal_year_format") or "YY-YY"
		label = _fiscal_label(self.fiscal_year, fmt)
		series = f"{prefix}-{label}"

		frappe.db.sql(
			"select name from `tabSolar Proposal` where company=%s and fiscal_year=%s for update",
			(self.company, self.fiscal_year),
		)
		last = frappe.db.sql(
			"""select max(proposal_sequence) from `tabSolar Proposal`
			   where company=%s and fiscal_year=%s""",
			(self.company, self.fiscal_year),
		)[0][0]
		self.proposal_sequence = (last or 0) + 1
		self.name = _proposal_name(series, self.company, self.proposal_sequence)

		# Defence in depth. The lock makes the allocation atomic and the abbreviation makes
		# it unique, but a name that already exists must never be handed back regardless -
		# it would surface as an IntegrityError from deep inside the insert.
		guard = 0
		while frappe.db.exists("Solar Proposal", self.name):
			guard += 1
			self.proposal_sequence += 1
			self.name = _proposal_name(series, self.company, self.proposal_sequence)
			if guard > 999:
				frappe.throw(
					_("Could not allocate a free proposal number for {0}.").format(self.company)
				)

	def set_fiscal_year(self):
		if self.fiscal_year:
			return
		from erpnext.accounts.utils import get_fiscal_year

		self.fiscal_year = get_fiscal_year(self.proposal_date or frappe.utils.today(), as_dict=True).name

	def validate(self):
		self.resolve_subject()
		self.fill_from_lead()
		self.fill_design_estimates()
		assert_same_company(self, LINKS)
		self.set_fiscal_year()
		self.pull_from_estimate()
		self.compose_file_name()
		self.sync_from_versions()

	def resolve_subject(self):
		"""Every proposal belongs to an enquiry, and every enquiry has one proposal.

		The lead is rarely typed - it is already known to the estimate this proposal quotes,
		or to the consumer that estimate is for - so it is filled in rather than asked for.
		"""
		first = self.design_estimates[0].solar_design_estimate if self.get("design_estimates") else None
		if not self.lead:
			if first or self.solar_design_estimate:
				self.lead = frappe.db.get_value("Solar Design Estimate", first or self.solar_design_estimate, "lead")
			if not self.lead and self.solar_consumer:
				self.lead = frappe.db.get_value("Solar Consumer", self.solar_consumer, "lead")
		if not (self.lead or self.solar_consumer):
			frappe.throw(
				_("Select a Lead or a Customer for this proposal."),
				frappe.MandatoryError,
				title=_("Nothing to Propose For"),
			)
		self.assert_single_per_lead()

	def fill_from_lead(self):
		"""Section 1 - who and where - from the lead, its consumer and its latest site survey.

		The site and connection fields are read-only here and always follow those records;
		the customer's name, mobile, email, location and district are filled only when blank,
		since they are what the proposal is addressed to and may be worded for it.
		"""
		values = proposal_defaults_for(self.lead, self.solar_consumer)
		if self.site_survey and self.solar_consumer:
			survey_consumer = frappe.db.get_value("Site Survey", self.site_survey, "solar_consumer")
			if survey_consumer and survey_consumer != self.solar_consumer:
				frappe.throw(_("Site survey {0} is of another customer.").format(self.site_survey))
		for fieldname in SITE_FIELDS:
			if fieldname in values:
				self.set(fieldname, values.get(fieldname))
		for fieldname in ("solar_consumer", "site_survey", "customer_name", "mobile_no", "email_id", "location", "district"):
			if not self.get(fieldname) and values.get(fieldname):
				self.set(fieldname, values[fieldname])

	def fill_design_estimates(self):
		"""Every design estimate of the lead, oldest first, unless rows were chosen already.

		The first row is the base - what the proposal is generated from and what the others
		are compared with - so the Base Design Estimate field follows it. A row must be an
		estimate of this lead (or its consumer), and appear once.
		"""
		if not self.get("design_estimates"):
			names = lead_estimates(self.lead, self.solar_consumer)
			if self.solar_design_estimate and self.solar_design_estimate not in names:
				names.insert(0, self.solar_design_estimate)
			elif self.solar_design_estimate in names:
				# An estimate chosen before the table existed stays the base.
				names.remove(self.solar_design_estimate)
				names.insert(0, self.solar_design_estimate)
			for name in names:
				self.append("design_estimates", {"solar_design_estimate": name})

		# An option taken off its design estimate is not quoted any more, though its own
		# estimate is kept.
		dropped = dropped_options([r.solar_design_estimate for r in self.design_estimates])
		if dropped:
			self.set("design_estimates", [r for r in self.design_estimates if r.solar_design_estimate not in dropped])
			for idx, row in enumerate(self.design_estimates, start=1):
				row.idx = idx

		seen = set()
		for row in self.design_estimates:
			if row.solar_design_estimate in seen:
				frappe.throw(_("Row {0}: design estimate {1} is listed twice.").format(row.idx, row.solar_design_estimate))
			seen.add(row.solar_design_estimate)
			est = frappe.db.get_value("Solar Design Estimate", row.solar_design_estimate,
				["lead", "solar_consumer", "estimate_date", "solar_package", "final_capacity_kw"], as_dict=True)
			if not est:
				continue
			if not _belongs(est, self.lead, self.solar_consumer):
				frappe.throw(_("Row {0}: design estimate {1} is for another customer.").format(row.idx, row.solar_design_estimate))
			row.estimate_date = est.estimate_date
			row.solar_package = est.solar_package
			row.capacity_kw = flt(est.final_capacity_kw)
			row.total_amount = flt(frappe.get_doc("Solar Design Estimate", row.solar_design_estimate).commercials()["total"])
			row.is_base = 1 if row.idx == 1 else 0
		if self.design_estimates:
			self.solar_design_estimate = self.design_estimates[0].solar_design_estimate

	def assert_single_per_lead(self):
		"""One proposal per lead. A re-quote is a version of it, not a second document."""
		if not self.lead:
			return
		existing = frappe.db.get_value(
			"Solar Proposal",
			{"lead": self.lead, "name": ["!=", self.name or ""], "docstatus": ["<", 2]},
			"name",
		)
		if existing:
			frappe.throw(
				_("Lead {0} already has proposal {1}. Open a new version on it rather than a second proposal.").format(
					self.lead, existing
				),
				title=_("Proposal Already Exists"),
			)

	def before_update_after_submit(self):
		"""Versions keep accruing after the proposal is issued, so the header must follow.

		Frappe runs `validate` only on a draft; a submitted document takes this path
		instead. Without it the header would freeze at whatever the proposal looked like
		on the day it was submitted, while the history underneath it moved on.
		"""
		self.sync_from_versions()

	def sync_from_versions(self):
		"""The header shows the newest version, so a list or a report reads current state.

		Nothing here is authoritative. Every value is a copy of the last row of the table,
		which is the record - the header exists because the proposal register, the number
		cards and the portal list all read flat fields.
		"""
		if not self.versions:
			self.current_version = 0
			return
		latest = self.versions[-1]
		self.current_version = latest.version_no
		self.proposal_pdf = latest.proposal_pdf
		self.proposal_file_name = latest.proposal_file_name or self.proposal_file_name
		self.sent_via = latest.sent_via or "Not Sent"
		self.sent_on = latest.sent_on
		self.sent_by = latest.sent_by
		self.lost_reason = latest.lost_reason
		# The client may take an earlier version than the newest (Version 2 of three): one
		# accepted is the proposal accepted.
		self.status = "Accepted" if any(v.outcome == "Accepted" for v in self.versions) else _status_of(latest)

	def pull_from_estimate(self):
		if not self.solar_design_estimate:
			return
		est = frappe.get_cached_doc("Solar Design Estimate", self.solar_design_estimate)
		self.capacity_kw = flt(est.final_capacity_kw)
		self.options_quoted = len(est.options)
		self.statutory_total = flt(est.statutory_total)

		row = None
		for option in est.options:
			if option.is_recommended:
				row = option
				break
		# What the estimate quotes - its commercials, as the PDF prints them. The option row
		# carries its inverter's package price, which a Pricing Options row (another panel
		# with that inverter) does not change.
		self.recommended_option_cost = flt(est.commercials().get("total")) or (
			flt(row.total_option_cost) if row else flt(est.total_project_cost))

		package = (row.solar_package if row else None) or est.solar_package
		if package:
			self.capacity_label = frappe.db.get_value("Solar Package", package, "specification_code")
		if not self.capacity_label:
			self.capacity_label = f"{flt(est.final_capacity_kw):g}KW"

		if not self.solar_consumer:
			self.solar_consumer = est.solar_consumer
		if self.solar_consumer and not self.customer_name:
			consumer = frappe.get_cached_doc("Solar Consumer", self.solar_consumer)
			self.customer_name = consumer.consumer_name
			self.mobile_no = consumer.mobile_no
			self.email_id = consumer.email_id

	def compose_file_name(self):
		"""The client's existing convention: sequence, series, date, capacity, customer."""
		pattern = get_value("proposal_file_name_pattern") or "{seq}-{series}-{date}-{capacity}-{customer_name}"
		prefix = series_prefix(self.company)
		fmt = get_value("proposal_fiscal_year_format") or "YY-YY"
		self.proposal_file_name = pattern.format(
			seq=self.proposal_sequence or "",
			series=f"{prefix}-{_fiscal_label(self.fiscal_year, fmt)}",
			date=getdate(self.proposal_date).strftime("%d.%m.%Y") if self.proposal_date else "",
			capacity=self.capacity_label or "",
			customer_name=self.customer_name or "",
		)

	def on_update(self):
		queue_auto_generate(self)

	def on_update_after_submit(self):
		queue_auto_generate(self)

	def on_submit(self):
		if self.solar_consumer:
			frappe.get_doc("Solar Consumer", self.solar_consumer).set_status("Proposed")
		self.supersede_previous()

	def supersede_previous(self):
		"""A new proposal for the same consumer supersedes the previous one, with a link."""
		if not self.solar_consumer:
			return
		previous = frappe.get_all(
			"Solar Proposal",
			filters={
				"solar_consumer": self.solar_consumer,
				"name": ["!=", self.name],
				"docstatus": 1,
				"status": ["not in", ["Superseded", "Lost", "Accepted"]],
			},
			pluck="name",
		)
		for name in previous:
			frappe.db.set_value(
				"Solar Proposal", name, {"status": "Superseded", "superseded_by": self.name}, update_modified=False
			)


#: Section 1's site and connection fields: read-only, always taken from the records.
SITE_FIELDS = ("tariff_code", "connection_type", "consumer_number", "discom", "discom_section",
	"taluk", "landmark", "google_location_url")


def lead_estimates(lead, solar_consumer=None):
	"""The lead's design estimates - draft or submitted - oldest first."""
	if not (lead or solar_consumer):
		return []
	# The lead decides; the consumer only for an estimate made without a lead.
	rows = frappe.get_all("Solar Design Estimate", filters={"docstatus": ["<", 2]},
		or_filters=[["lead", "=", lead or "__none__"], ["solar_consumer", "=", solar_consumer or "__none__"]],
		fields=["name", "lead", "solar_consumer"], order_by="creation asc")
	dropped = dropped_options([r.name for r in rows])
	return [r.name for r in rows if _belongs(r, lead, solar_consumer) and r.name not in dropped]


def dropped_options(names):
	"""Those of `names` saved as an option of a design estimate and since taken off it (the x on
	the design page): the estimate stays, but no proposal quotes it."""
	names = [n for n in names or [] if n]
	if not names:
		return set()
	rows = frappe.get_all("Solar Design Estimate", filters={"name": ["in", names], "parent_estimate": ["is", "set"]},
		fields=["name", "parent_estimate"])
	if not rows:
		return set()
	parents = set(frappe.get_all("Solar Design Estimate", filters={"name": ["in", list({r.parent_estimate for r in rows})]},
		pluck="name"))
	listed = set(frappe.get_all("Design Estimate Sizing Option",
		filters={"parenttype": "Solar Design Estimate", "parent": ["in", list(parents) or ["__none__"]]}, pluck="design_estimate"))
	# An estimate whose design is gone stands on its own.
	return {r.name for r in rows if r.parent_estimate in parents and r.name not in listed}


def _belongs(estimate, lead, solar_consumer):
	"""Whether an estimate is this customer's: by its lead, else by its consumer."""
	if lead and estimate.lead:
		return estimate.lead == lead
	if solar_consumer and estimate.solar_consumer:
		return estimate.solar_consumer == solar_consumer
	return True


def proposal_defaults_for(lead, solar_consumer=None):
	"""What section 1 holds for this lead: from the lead, its consumer and its site survey."""
	values = {}
	lead_doc = frappe.db.get_value("Lead", lead, ["salutation", "lead_name", "company_name", "mobile_no", "email_id", "city",
		"district", "solar_consumer", "site_survey", "discom", "discom_section", "consumer_number",
		"connection_type"], as_dict=True) if lead else None
	consumer = solar_consumer or (lead_doc.solar_consumer if lead_doc else None)
	con = frappe.db.get_value("Solar Consumer", consumer, ["salutation", "consumer_name", "mobile_no", "email_id", "site_survey",
		"tariff_category", "discom", "discom_section", "consumer_number", "connection_type", "taluk", "landmark",
		"google_location_url", "village", "local_body_name"], as_dict=True) if consumer else None
	survey = (con.site_survey if con else None) or (lead_doc.site_survey if lead_doc else None)
	pick = lambda field: (con.get(field) if con else None) or (lead_doc.get(field) if lead_doc and field in lead_doc else None)

	values["solar_consumer"] = consumer
	values["salutation"] = pick("salutation")
	values["customer_name"] = (con.consumer_name if con else None) or (lead_doc.lead_name if lead_doc else None)
	values["mobile_no"] = pick("mobile_no")
	values["email_id"] = pick("email_id")
	values["site_survey"] = survey
	values["tariff_code"] = con.tariff_category if con else None
	values["discom"] = pick("discom")
	values["discom_section"] = pick("discom_section")
	values["consumer_number"] = pick("consumer_number")
	values["connection_type"] = pick("connection_type")
	values["taluk"] = con.taluk if con else None
	values["landmark"] = con.landmark if con else None
	values["google_location_url"] = con.google_location_url if con else None
	district = frappe.db.get_value("Indian District", lead_doc.district, "district_name") if lead_doc and lead_doc.district else None
	if not district and values["discom_section"]:
		district = frappe.db.get_value("DISCOM Section", values["discom_section"], "district")
	values["district"] = district
	place = (con.village or con.local_body_name) if con else None
	values["location"] = place or (lead_doc.city if lead_doc else None) or district
	return values


@frappe.whitelist()
def proposal_defaults(lead=None, solar_consumer=None):
	"""Section 1 and the design estimates for a lead, for the form to fill as it is chosen."""
	if lead:
		frappe.has_permission("Lead", "read", lead, throw=True)
	values = proposal_defaults_for(lead, solar_consumer)
	estimates = lead_estimates(lead, values.get("solar_consumer"))
	return {"values": values, "site_fields": list(SITE_FIELDS), "estimates": [
		frappe.db.get_value("Solar Design Estimate", n, ["name", "estimate_date", "solar_package", "final_capacity_kw"], as_dict=True)
		for n in estimates
	]}


def series_prefix(company=None):
	"""The proposal series prefix: the company's own (Company > Proposal Series Prefix), else the
	site's for the site's own company, else one from the company's abbreviation."""
	from a3_sola.api.quotation_format import is_home

	own = (frappe.get_cached_value("Company", company, "a3s_proposal_series_prefix") if company else None) or ""
	if own.strip():
		return own.strip()
	if not is_home(company):
		return "{0}-PROP".format(frappe.get_cached_value("Company", company, "abbr"))
	return get_value("proposal_series_prefix") or "RENC-PROP"


def _proposal_name(series, company, sequence):
	"""`RENC-PROP-26-27-SSE-0001` - series, company, number.

	The company code sits before the number so one company's proposals sort together, and
	so the number itself still reads as the sequence the client quotes.
	"""
	abbr = frappe.get_cached_value("Company", company, "abbr") if company else None
	abbr = (abbr or "").strip().upper()
	return f"{series}-{abbr}-{sequence:04d}" if abbr else f"{series}-{sequence:04d}"


def _fiscal_label(fiscal_year, fmt):
	"""2026-2027 -> '26-27' (YY-YY) or '2026-27' (YYYY-YY)."""
	if not fiscal_year:
		return ""
	parts = str(fiscal_year).split("-")
	if len(parts) != 2:
		return str(fiscal_year)
	start, end = parts[0].strip(), parts[1].strip()
	if fmt == "YYYY-YY":
		return f"{start}-{end[-2:]}"
	return f"{start[-2:]}-{end[-2:]}"


def _status_of(version):
	"""The header status a version implies. One place, so the two can never disagree."""
	outcome = version.outcome or "Awaiting Response"
	if outcome == "Accepted":
		return "Accepted"
	if outcome in ("Rejected", "Lost"):
		return "Lost"
	if version.sent_on:
		return "Sent"
	if version.proposal_pdf:
		return "Generated"
	return "Draft"


def _version_file_name(doc, version_no):
	"""Version one keeps the client's file-name convention exactly; later ones are marked.

	Their convention has no revision in it, because their spreadsheet only ever held one
	row per proposal. A second version still has to be a different file on disk and a
	different attachment, so it carries a suffix rather than silently overwriting the first.
	"""
	base = doc.proposal_file_name or doc.name
	return base if version_no <= 1 else f"{base}-R{version_no}"


def _open_version(doc, notes=None):
	"""Append a new version, snapshotting what is being quoted right now."""
	doc.pull_from_estimate()
	doc.compose_file_name()
	version_no = (doc.versions[-1].version_no if doc.versions else 0) + 1
	return doc.append(
		"versions",
		{
			"version_no": version_no,
			"version_date": now_datetime(),
			"solar_design_estimate": doc.solar_design_estimate,
			"capacity_label": doc.capacity_label,
			"capacity_kw": flt(doc.capacity_kw),
			"options_quoted": doc.options_quoted,
			"recommended_option_cost": flt(doc.recommended_option_cost),
			"proposal_file_name": _version_file_name(doc, version_no),
			"sent_via": "Not Sent",
			"outcome": "Awaiting Response",
			"notes": notes or None,
		},
	)


def _current_version(doc):
	return doc.versions[-1] if doc.versions else None


def version_is_out(version):
	"""Whether a version has gone to the client - sent, or answered. Its PDF is then the
	record of what was offered, so it is never rendered again: a change is a new version."""
	return bool(version and (version.sent_on or (version.outcome or "Awaiting Response") != "Awaiting Response"))


def _save_version_change(doc):
	"""Persist a version change, on a submitted proposal as much as a draft one.

	Every field on a version is written by code and read-only on the form, and the table
	is allow-on-submit, so the guard that would refuse this is only protecting fields that
	nobody can type into. The history has to keep growing after the proposal is issued -
	that is the whole point of it.
	"""
	doc.flags.ignore_validate_update_after_submit = True
	doc.save()
	from a3_sola.api import outreach

	outreach.refresh_lead(doc.lead)  # sent or answered: its follow-up stages move
	return doc


def _make_base(doc, estimate, options=None):
	"""Quote `estimate` from now on: first in the proposal's estimates, which is what the PDF
	and the next version are drawn from. A changed design saved as an estimate of its own
	leaves the earlier versions' estimates - and so what they quoted - as they were.

	`options` are further estimates the version offers beside it (made with it on Revise):
	listed straight after it."""
	options = [o for o in dict.fromkeys(options or []) if o and o != estimate]
	for name in [estimate] + options:
		if not frappe.db.exists("Solar Design Estimate", name):
			frappe.throw(_("Design estimate {0} does not exist.").format(name))
	rows = [r.solar_design_estimate for r in doc.get("design_estimates") or [] if r.solar_design_estimate]
	if rows[:1] == [estimate] and all(o in rows for o in options):
		doc.solar_design_estimate = estimate
		return
	rows = [estimate] + options + [r for r in rows if r != estimate and r not in options]
	doc.set("design_estimates", [])
	for idx, name in enumerate(rows, start=1):
		doc.append("design_estimates", {"solar_design_estimate": name, "is_base": 1 if idx == 1 else 0})
	doc.solar_design_estimate = estimate


def version_choices(doc, quoted=None):
	"""The versions a quotation can be raised for, newest first, each saying what it quoted,
	whether its estimate was changed after it was raised - the quotation is built from the
	estimate as it is now - and the quotation it already has (`quoted`: version_quotations)."""
	quoted = version_quotations(doc) if quoted is None else quoted
	out = []
	for v in reversed(doc.get("versions") or []):
		modified = frappe.db.get_value("Solar Design Estimate", v.solar_design_estimate, "modified") \
			if v.solar_design_estimate else None
		out.append({
			"version_no": v.version_no,
			"estimate": v.solar_design_estimate or "",
			"cost": flt(v.recommended_option_cost),
			"raised": frappe.utils.format_datetime(v.version_date, "d MMM, h:mm a") if v.version_date else "",
			"outcome": v.outcome or "Awaiting Response",
			"changed_after": bool(modified and v.version_date and modified > v.version_date),
			"quotation": quoted[cint(v.version_no)].name if cint(v.version_no) in quoted else "",
		})
	return out


@frappe.whitelist()
def add_version(solar_proposal, solar_design_estimate=None, notes=None, options=None):
	"""Re-quote: open a new version of this proposal rather than a second proposal.

	Pass a design estimate to quote a different one - a revised system after the customer
	asked for a bigger array, say - and `options`, the estimates offered beside it (a list,
	or its JSON). The previous version stays exactly as it was sent.
	"""
	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("write")
	if isinstance(options, str):
		options = frappe.parse_json(options) if options.lstrip().startswith("[") else [options]
	if solar_design_estimate or options:
		_make_base(doc, solar_design_estimate or doc.solar_design_estimate, options or [])
		if cint(doc.docstatus) == 1:
			# A submitted proposal skips validate, which fills the rows: their package, size, total.
			doc.fill_design_estimates()
	row = _open_version(doc, notes)
	_save_version_change(doc)
	return {"version_no": row.version_no, "status": doc.status}


@frappe.whitelist()
def record_dispatch(solar_proposal, sent_via="WhatsApp", client_reference=None):
	"""Record that this version went to the customer, and advance the lead's cadence."""
	if sent_via not in DISPATCH_CHANNELS:
		frappe.throw(
			_("{0} is not a way this proposal can be sent.").format(sent_via), title=_("Unknown Channel")
		)
	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("write")

	version = _current_version(doc) or _open_version(doc)
	version.sent_via = sent_via
	version.sent_on = now_datetime()
	version.sent_by = frappe.session.user
	if client_reference:
		version.notes = client_reference
	_save_version_change(doc)

	if doc.lead:
		from a3_sola.api import outreach

		outreach.log_outreach(
			doc.lead,
			channel=sent_via if sent_via in ("WhatsApp", "Email") else "Email",
			outreach_step="Completed: Proposal Sent",
			call_status="Not Applicable",
			outcome=_("Proposal {0} version {1} sent").format(doc.name, version.version_no),
		)
	return {"version_no": version.version_no, "status": doc.status}


@frappe.whitelist()
def record_response(solar_proposal, outcome, client_comments=None, lost_reason=None):
	"""Record what the customer said about the version they were sent.

	Accepting is what makes a commercial quotation possible; it is recorded here rather
	than on the estimate because it is a thing the customer said about a document that
	was sent to them on a date, and that belongs with the dispatch record.
	"""
	if outcome not in CLIENT_OUTCOMES:
		frappe.throw(_("{0} is not a recognised outcome.").format(outcome), title=_("Unknown Outcome"))
	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("write")

	version = _current_version(doc)
	if not version:
		frappe.throw(
			_("Nothing has been sent to the customer yet, so there is no response to record."),
			title=_("No Version Issued"),
		)
	if outcome in ("Rejected", "Lost") and not (lost_reason or "").strip():
		frappe.throw(_("Give the reason this proposal was lost."), frappe.MandatoryError)

	version.outcome = outcome
	version.responded_on = now_datetime()
	version.client_comments = (client_comments or "").strip() or None
	version.lost_reason = (lost_reason or "").strip() or None if outcome in ("Rejected", "Lost") else None
	_save_version_change(doc)
	return {"version_no": version.version_no, "status": doc.status}


#: The print the proposal goes out as: the client's document, cover to way forward. The
#: earlier one-format print stays available on the desk's Print menu.
PRINT_FORMAT = "Solar Proposal Document"


def proposal_print_format(doc=None):
	"""The print `doc` goes out as: its company's default for proposals (api/print_formats),
	else PRINT_FORMAT."""
	from a3_sola.api.print_formats import print_format_for

	base = PRINT_FORMAT if frappe.db.exists("Print Format", PRINT_FORMAT) else "Solar Proposal"
	return print_format_for(doc, base) if doc else base


@frappe.whitelist()
def generate_proposal(solar_proposal):
	"""Render the PDF, name it on the client's convention, and render the greeting message."""
	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("write")
	return _generate(doc)


# ------------------------------------------------------------------ made on save
def queue_auto_generate(doc):
	"""A proposal saved while its current version has not gone to the client gets its PDF
	made - Version 1 opened on the first save - in the background, once the save is
	committed: the person never has to click Generate. Not while the design estimate has no
	price (the PDF would quote nothing), not for a version already out (it is kept as sent),
	and not from the render's own save."""
	if doc.flags.from_auto_generate or frappe.flags.in_patch or frappe.flags.in_migrate \
			or frappe.flags.in_install or frappe.flags.in_import:
		return
	if not auto_generate_due(doc):
		return
	frappe.enqueue(
		"a3_sola.solar_crm.doctype.solar_proposal.solar_proposal.auto_generate",
		queue="short", job_id=f"proposal-pdf::{doc.name}", deduplicate=True,
		enqueue_after_commit=True, solar_proposal=doc.name,
	)


def queue_for_estimate(estimate):
	"""A design estimate was saved: every proposal quoting it - as its base or as an option -
	gets its PDF made again (queue_auto_generate checks each is still with us and priced)."""
	if frappe.flags.in_patch or frappe.flags.in_migrate or frappe.flags.in_install or frappe.flags.in_import:
		return
	names = set(frappe.get_all("Solar Proposal", filters={"solar_design_estimate": estimate, "docstatus": ["<", 2]}, pluck="name"))
	names |= set(frappe.get_all("Solar Proposal Estimate", filters={"solar_design_estimate": estimate,
		"parenttype": "Solar Proposal"}, pluck="parent"))
	for name in sorted(names):
		queue_auto_generate(frappe.get_doc("Solar Proposal", name))


def auto_generate_due(doc):
	"""Whether the proposal's PDF should be made now: it has a priced design estimate, and its
	current version (if any) is still with us."""
	if doc.docstatus == 2 or not doc.solar_design_estimate or version_is_out(_current_version(doc)):
		return False
	if not frappe.db.exists("Solar Design Estimate", doc.solar_design_estimate):
		return False
	total = frappe.get_doc("Solar Design Estimate", doc.solar_design_estimate).commercials().get("total")
	return flt(total) > 0


def auto_generate(solar_proposal):
	"""The background render queue_auto_generate asks for, checked again on the saved record."""
	# One render at a time - an event visitor opening their link renders it too (api/event_proposal) -
	# and the lock first, so what is read after it is current (repeatable read).
	if not frappe.db.sql("select name from `tabSolar Proposal` where name=%s for update", solar_proposal):
		return
	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	if not auto_generate_due(doc):
		return
	doc.flags.from_auto_generate = True
	_generate(doc)
	frappe.db.commit()


def _generate(doc):
	from frappe.utils.pdf import get_pdf
	from frappe.utils.print_format import download_pdf  # noqa: F401  (ensures print deps load)

	doc.flags.from_auto_generate = True
	if not doc.solar_design_estimate:
		# Saved without one is fine; the PDF is the estimate's design, so not before it has one.
		frappe.throw(_("Add a design estimate to this proposal before generating its PDF."),
			frappe.MandatoryError, title=_("No Design Estimate"))

	# The first Generate is what opens version one; there is no document to send before it.
	version = _current_version(doc)
	if version_is_out(version):
		# Rendering again would put today's design into the PDF the client already has.
		frappe.throw(
			_("Version {0} has already gone to the client, so its PDF is kept as sent. "
			  "Click Revise to open Version {1}, then generate that.").format(version.version_no, version.version_no + 1),
			title=_("Revise first"),
		)
	if not version:
		version = _open_version(doc)
	else:
		# Not out yet: the version quotes the design as it is today, so its snapshot follows.
		doc.pull_from_estimate()
		for field in ("capacity_label", "options_quoted"):
			version.set(field, doc.get(field))
		for field in ("capacity_kw", "recommended_option_cost"):
			version.set(field, flt(doc.get(field)))
		version.solar_design_estimate = doc.solar_design_estimate
	_save_version_change(doc)
	version = _current_version(doc)

	html = frappe.get_print(doc.doctype, doc.name, print_format=proposal_print_format(doc), no_letterhead=0)
	pdf = get_pdf(html)

	file_name = f"{version.proposal_file_name or doc.proposal_file_name or doc.name}.pdf"
	existing = frappe.get_all(
		"File", filters={"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "file_name": file_name}
	)
	for row in existing:
		frappe.delete_doc("File", row.name, ignore_permissions=True)

	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
			"is_private": 1,
			"content": pdf,
		}
	).insert(ignore_permissions=True)

	version.proposal_pdf = file_doc.file_url
	doc.greeting_message = render_greeting(doc)
	# `sync_from_versions` puts the PDF and the status on the header from this row.
	_save_version_change(doc)
	return {"file_url": file_doc.file_url, "file_name": file_name, "version_no": version.version_no}


def render_greeting(doc):
	"""The message the client pastes into WhatsApp, with their formatting preserved."""
	from a3_sola.api import outreach

	template = frappe.db.get_value(
		"Outreach Message Template",
		{"step_name": "Completed: Proposal Sent", "channel": "WhatsApp", "is_active": 1, "company": doc.company},
		"name",
	) or frappe.db.get_value(
		"Outreach Message Template",
		{"step_name": "Completed: Proposal Sent", "channel": "WhatsApp", "is_active": 1},
		"name",
	)
	if not template:
		return ""
	return outreach.render_message(template, doc, {"proposal": doc, "first_name": (doc.customer_name or "").split(" ")[0]})


@frappe.whitelist()
def mark_sent(solar_proposal, sent_via="WhatsApp"):
	"""Record dispatch of the current version. Kept as the name the desk already calls."""
	record_dispatch(solar_proposal, sent_via=sent_via)
	return frappe.db.get_value("Solar Proposal", solar_proposal, "status")


@frappe.whitelist()
def create_quotation(solar_proposal, version_no=None, solar_design_estimate=None):
	"""Raise the commercial quotation for the version the customer accepted.

	The proposal is the offer; the quotation is what books it. This does not price anything
	itself - it hands the accepted version's estimate to the same builder the portal's cost
	estimate screen uses, so the items, the taxes and the solar figures are produced exactly
	once and in one place.

	`solar_design_estimate` is the option the client took, when it is not the version's own:
	any of the proposal's options, of this version or an earlier one (version_options).
	"""
	from a3_sola.api import cost_estimate

	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("read")
	frappe.has_permission("Quotation", "create", throw=True)
	if solar_design_estimate:
		from a3_sola.api.proposal_comparison import version_options

		if solar_design_estimate not in version_options(doc)[0]:
			frappe.throw(_("Design estimate {0} is not one of the options of {1}.").format(solar_design_estimate, doc.name))

	if not doc.versions:
		# Nothing issued yet: the proposal has one quotation.
		existing = frappe.db.get_value("Quotation", {"solar_proposal": doc.name, "docstatus": ["<", 2]}, "name")
		if existing:
			return {"name": existing, "route": cost_estimate.route_of(existing), "existing": True}

	if version_no:
		# The version the client chose - not necessarily the newest. Choosing it is their
		# acceptance, recorded on that version; the others stay as they were.
		version = next((v for v in doc.versions if cint(v.version_no) == cint(version_no)), None)
		if not version:
			frappe.throw(_("Version {0} is not on {1}.").format(version_no, doc.name))
		# Each version is quoted once: the one it has is opened, not a second one made.
		existing = version_quotations(doc).get(cint(version.version_no))
		if existing:
			return {"name": existing.name, "route": cost_estimate.route_of(existing.name), "existing": True}
		if version.outcome != "Accepted":
			doc.check_permission("write")
			version.outcome = "Accepted"
			version.responded_on = now_datetime()
			version.lost_reason = None
			_save_version_change(doc)
	else:
		# The latest version the client accepted.
		version = next((v for v in reversed(doc.versions or []) if v.outcome == "Accepted"), None)
		if not version:
			frappe.throw(
				_("Record the customer's acceptance on a version before raising a quotation."),
				title=_("Not Accepted Yet"),
			)
		existing = version_quotations(doc).get(cint(version.version_no))
		if existing:
			return {"name": existing.name, "route": cost_estimate.route_of(existing.name), "existing": True}

	estimate_name = solar_design_estimate or version.solar_design_estimate or doc.solar_design_estimate
	if not estimate_name:
		frappe.throw(_("This version quotes no design estimate."), frappe.MandatoryError)
	estimate = frappe.get_doc("Solar Design Estimate", estimate_name)

	quotation_to, party_name = _quotation_party(doc)
	option = _recommended_option(estimate)
	if not ((option and option.solar_package) or estimate.solar_package):
		# Quoted without a package, the line has no item to sell - say what to fix, not that.
		frappe.throw(
			_("Design estimate {0} has no package chosen. Choose one on its Package & Sizing row, "
				"save it, then regenerate this proposal.").format(estimate.name),
			title=_("No Package Chosen"),
		)

	# The line says what it sells: the quoted estimate's package, as the proposal names its
	# capacity (pull_from_estimate) - not the proposal's, which may be another option's.
	package = (option.solar_package if option else None) or estimate.solar_package
	label = frappe.db.get_value("Solar Package", package, "specification_code") or f"{flt(estimate.final_capacity_kw):g}KW"
	payload = {
		"company": doc.company,
		"quotation_to": quotation_to,
		"party_name": party_name,
		"solar_consumer": doc.solar_consumer,
		"solar_design_estimate": estimate.name,
		"solar_proposal": doc.name,
		"selected_option": option.option_name if option else None,
		"solar_package": (option.solar_package if option else None) or estimate.solar_package,
		"items": [
			{
				"solar_package": (option.solar_package if option else None) or estimate.solar_package,
				"package_option": option.option_name if option else None,
				"qty": 1,
				"rate": flt(option.total_option_cost) if option else flt(estimate.total_project_cost),
				"description": _("{0} - {1}").format(label or "", option.option_name if option else "")
				.strip(" -")
				or None,
			}
		],
	}
	summary = cost_estimate.save(payload)
	# Which version it books, written by this alone (a read-only field, not the builder's).
	frappe.db.set_value("Quotation", summary["name"], "solar_proposal_version", cint(version.version_no), update_modified=False)
	return {"name": summary["name"], "route": cost_estimate.route_of(summary["name"]), "existing": False}


#: What a proposal's quotations are read with (version_quotations).
QUOTATION_FIELDS = ("name", "transaction_date", "status", "docstatus", "solar_proposal", "solar_proposal_version",
	"solar_design_estimate", "creation")


def version_quotations(doc, quotations=None):
	"""{version number: quotation} for the proposal's quotations not cancelled, the newest
	where a version has two. A quotation names its version (create_quotation); one made before
	that, or elsewhere, is the version it quotes the estimate of (quoted_version_of).

	`quotations` are the proposal's, read with QUOTATION_FIELDS newest first, when the caller
	has them already (a list of proposals reads them all at once)."""
	if quotations is None:
		quotations = frappe.get_all("Quotation", filters={"solar_proposal": doc.name, "docstatus": ["<", 2]},
			fields=list(QUOTATION_FIELDS), order_by="creation desc")
	out = {}
	for q in quotations:
		number = cint(q.get("solar_proposal_version")) or quoted_version_of(doc, q)
		if number and number not in out:
			out[number] = q
	return out


def quoted_version_of(doc, quotation):
	"""The version a quotation that does not name one was raised for: of those raised before it
	(any, when none was), the one quoting its estimate - or the estimate that is an option of -
	the accepted one first; else the latest accepted. None when there is none."""
	estimate = quotation.get("solar_design_estimate")
	estimates = {estimate, frappe.db.get_value("Solar Design Estimate", estimate, "parent_estimate") if estimate else None}
	estimates.discard(None)
	estimates.discard("")
	made = quotation.get("creation")
	newest_first = list(reversed(doc.get("versions") or []))
	before = [v for v in newest_first if not (made and v.version_date and get_datetime(v.version_date) > get_datetime(made))]
	versions = before or newest_first
	quoting = [v for v in versions if v.solar_design_estimate in estimates]
	for found in ([v for v in quoting if v.outcome == "Accepted"], quoting, [v for v in versions if v.outcome == "Accepted"]):
		if found:
			return cint(found[0].version_no)
	return None


def _quotation_party(doc):
	"""Who the quotation is addressed to: the consumer's customer if there is one, else the lead."""
	if doc.solar_consumer:
		customer = frappe.db.get_value("Solar Consumer", doc.solar_consumer, "customer")
		if customer:
			return "Customer", customer
	if doc.lead:
		return "Lead", doc.lead
	frappe.throw(
		_("This proposal has neither a customer nor a lead to address a quotation to."),
		frappe.MandatoryError,
		title=_("Nobody to Quote"),
	)


def _recommended_option(estimate):
	for option in estimate.options:
		if option.is_recommended:
			return option
	return estimate.options[0] if estimate.options else None


@frappe.whitelist()
def get_whatsapp_link(solar_proposal):
	"""A WhatsApp chat link prefilled with the greeting, so sending is one tap."""
	from a3_sola.api import outreach

	doc = frappe.get_doc("Solar Proposal", solar_proposal)
	doc.check_permission("read")
	message = doc.greeting_message or render_greeting(doc)
	return outreach.whatsapp_link(doc.mobile_no, message)
