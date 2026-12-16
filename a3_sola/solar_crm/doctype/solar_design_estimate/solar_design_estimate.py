# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The analytical heart of Phase 1.

Every number on this document is computed by `a3_sola.api.*` and none is typed. In
particular no statutory fee, warranty term, regulatory threshold or yield figure may
appear as a literal here — they each have exactly one home and this document reads them.
"""

import hashlib
import json
import math
import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from a3_sola.api import calculations, package_bom_tables, package_items, regulation, statutory
from a3_sola.api.expenses import fill_expense_tables
from a3_sola.api.naming import set_name
from a3_sola.api.permissions import assert_same_company
from a3_sola.api.company_defaults import company_default
from a3_sola.api.settings import get_float, get_value
from a3_sola.solar_crm.doctype.balance_of_system_package.balance_of_system_package import package_for
from a3_sola.solar_crm.doctype.component_technology.component_technology import technology_name
from a3_sola.solar_crm.doctype.inverter_model import inverter_model
from a3_sola.solar_crm.doctype.kseb_tariff_category.kseb_tariff_category import kseb_code
from a3_sola.solar_crm.doctype.solar_package.solar_package import (
	combination,
	default_inverter,
	default_module,
	default_price,
	default_prices,
	default_system_items,
	inverter_phase,
	inverters_for_phase,
	option_unit_rate,
	options,
	package_components,
	package_cost,
	pricing_combinations,
	pricing_option,
	package_phases,
	price_for,
)

#: The package and sizing fields a sizing option row carries, and the recommended row sets.
SIZING_FIELDS = (
	"connection_type", "override_capacity_kw", "subsidy_option", "subsidy_scheme", "solar_package", "system_type",
)

#: Each option row chooses one of its package's panels, inverters and batteries: the
#: System & Options table it prices, and the make field shared by the row and that table.
COMPONENT_CHOICES = (("panels", "panel_make"), ("inverters", "inverter_make"), ("batteries", "battery_make"))

#: What a lead's consumption is assumed to be quoted against, since a lead records no
#: billing cycle of its own. Matches the Solar Consumer field default.
DEFAULT_BILLING_FREQUENCY = "Bimonthly"
#: The Building Type an estimate starts with, by the consumer's category (proposal: Site Location).
BUILDING_BY_CATEGORY = {
	"Residential": "Residence Building", "Group Housing": "Residential Apartment",
	"Commercial": "Commercial Building", "Industrial": "Industrial Building", "Government": "Government Building",
}

#: An estimate's BOM tables: (its field, the package table it is copied from, the label).
ESTIMATE_BOMS = (
	("material_bom", "material_bom", "Materials"),
	("structure_bom", "structure_boms", "Structure"),
	("bom_expenses", "expenses", "Expenses"),
)
# Copied from the package's row: what it is, and - a bundle's or BOM's item - what it came from.
BOM_ROW_FIELDS = ("item", "description", "category", "uom", "qty", "rate", "amount",
	"bundle_type", "bundle_ref", "bundle_qty", "bundle_key")

LINKS = (
	("lead", "Lead"),
	("solar_consumer", "Solar Consumer"),
	("site_survey", "Site Survey"),
	("subsidy_scheme", "Subsidy Scheme"),
	("electricity_tariff", "Electricity Tariff"),
	("solar_package", "Solar Package"),
)


class SolarDesignEstimate(Document):
	def autoname(self):
		set_name(self, "design_series_prefix", ".YYYY.-.#####", fallback="SOL-DSN")

	def validate(self):
		self.apply_sizing_options()
		self.set_dcr_from_package()
		self.validate_package_system_type()
		self.resolve_subject()
		self.default_subsidy_scheme()
		assert_same_company(self, LINKS)
		self.load_context()
		self.compute_sizing()
		self.seed_option_from_package()
		if not self.sync_kit_from_options():
			self.fill_from_package()
		self.fill_add_ons_from_package()
		self.compute_add_ons()
		self.apply_component_choices()
		self.keep_one_priced()
		self.record_component_choices()
		self.compute_panels()
		self.apply_inverter_models()
		self.compute_inverters()
		self.warranty_extension_from_model()
		self.compute_batteries()
		self.validate_priced_equipment()
		self.compute_balance_of_system()
		self.no_dcdb_for_microinverter()
		self.fill_boms_from_package()
		self.open_kits()
		self.compute_boms()
		self.price_equipment()
		self.validate_extra_amount()
		self.compute_options()
		self.compute_generation_and_savings()
		self.compute_statutory()
		self.compute_expenses()
		self.build_quoted_options()
		self.check_regulation()
		self.compute_commercials()
		self.validate_subsidy_conditions()

	def set_dcr_from_package(self):
		"""DCR Compliant is the package's. Fetched values are set before `validate`, while the
		package is still the one the estimate had - the option row's comes in only with
		apply_sizing_options - so it is read again here, from the package now chosen."""
		self.is_dcr_compliant = cint(frappe.db.get_value("Solar Package", self.solar_package, "is_dcr_compliant")) \
			if self.solar_package else 0

	# ---------------------------------------------------------- sizing options
	def apply_sizing_options(self):
		"""Make the recommended sizing option the estimate's own package and sizing.

		An estimate may offer several combinations of package and sizing side by side. The
		system, the commercials and every check are worked out for one of them - the
		recommended row - so its values are copied into the header fields that all of that
		already reads. An estimate with no rows yet gets one from its header, so the table
		always says what the estimate is built on.
		"""
		if not self.get("sizing_options"):
			if self.solar_package or flt(self.override_capacity_kw) or self.connection_type:
				self.append("sizing_options", {field: self.get(field) for field in SIZING_FIELDS})
				self.sizing_options[0].is_recommended = 1
			return

		recommended = [row for row in self.sizing_options if row.is_recommended]
		# On the desk the sizing table is hidden and the package details are edited in
		# place: a change made there goes into the recommended row, which the estimate
		# follows, rather than being overwritten by it.
		before = self.get_doc_before_save() if not self.is_new() else None
		if before and recommended:
			for field in SIZING_FIELDS:
				if self.get(field) != before.get(field):
					recommended[0].set(field, self.get(field))
		if len(recommended) > 1:
			frappe.throw(
				_("Only one sizing option can be recommended; rows {0} are.").format(
					", ".join(str(row.idx) for row in recommended)
				),
				title=_("Sizing Options"),
			)
		if not recommended:
			self.sizing_options[0].is_recommended = 1
			recommended = [self.sizing_options[0]]

		problems = []
		for row in self.sizing_options:
			if row.subsidy_option != "With Subsidy":
				row.subsidy_scheme = None
				if row.solar_package and frappe.db.get_value("Solar Package", row.solar_package, "is_dcr_compliant"):
					problems.append(_("Row {0}: package {1} is a subsidy (DCR) package; without subsidy, choose a non-DCR package.").format(
						row.idx, row.solar_package))
			elif row.system_type == "Off-Grid":
				problems.append(_("Row {0}: with subsidy, the system cannot be Off-Grid.").format(row.idx))
			if flt(row.override_capacity_kw) < 0:
				problems.append(_("Row {0}: capacity cannot be negative.").format(row.idx))
			if row.solar_package and row.connection_type:
				phases = package_phases(row.solar_package)
				if phases and row.connection_type not in phases:
					problems.append(_("Row {0}: package {1} has no {2} inverter; it is for {3}.").format(
						row.idx, row.solar_package, row.connection_type, " / ".join(sorted(phases))))
		saved_elsewhere = recommended[0].get("design_estimate")
		if saved_elsewhere and saved_elsewhere != self.name:
			problems.append(_("Row {0} is saved as its own estimate {1}, so it cannot be this estimate's recommended option. Open {1} instead.").format(
				recommended[0].idx, saved_elsewhere))
		if problems:
			frappe.throw("<br>".join(problems), title=_("Sizing Options"))

		for row in self.sizing_options:
			self.settle_row_components(row)
		for field in SIZING_FIELDS:
			self.set(field, recommended[0].get(field))

	def settle_row_components(self, row):
		"""Give an option row one panel, one inverter and - for Off-Grid and Hybrid - one
		battery, each from its own package; the package's default where none is chosen, or
		where the one chosen is not the package's (its package changed under it)."""
		if not row.solar_package:
			for _table, field in COMPONENT_CHOICES:
				row.set(field, None)
			row.package_cost = 0
			return
		choices = package_components(row.solar_package, row.connection_type or self.connection_type)
		# An option made from one of the package's Pricing Options is that row: its panel, its
		# inverter, its price. A row its package no longer has (the package changed) is let go.
		combo = combination(row.solar_package, row.get("pricing_option"))
		if row.get("pricing_option") and (not combo or (row.connection_type and
				inverter_phase(frappe.get_cached_doc("Solar Package", row.solar_package), combo.inverter) not in ("", row.connection_type))):
			row.pricing_option, combo = None, None
		if combo:
			row.inverter_make = combo.inverter.inverter_make
			row.panel_make = combo.module.module_make
		for table, field in COMPONENT_CHOICES:
			offered = choices[table]
			if table == "batteries" and row.system_type not in ("Off-Grid", "Hybrid"):
				offered = []
			if not offered:
				row.set(field, None)
			elif row.get(field) not in {o["value"] for o in offered}:
				row.set(field, next((o["value"] for o in offered if o["default"]), offered[0]["value"]))
		# The row's price: its Pricing Options row's, else the package built with the inverter it chooses.
		inverter = next((o for o in choices["inverters"] if o["value"] == row.inverter_make), None)
		row.package_cost = flt(combo.cost) if combo and flt(combo.cost) else \
			flt(inverter["cost"]) if inverter and flt(inverter["cost"]) else choices["package_cost"]

	def recommended_sizing_row(self):
		return next((row for row in self.get("sizing_options") or [] if row.is_recommended), None)

	def apply_component_choices(self):
		"""Price the panel, inverter and battery the recommended option row chooses.

		The chosen make's row of each table is priced and the table's other rows become
		Options. Done when the choice is new or changed - a new estimate, a row whose package
		or makes changed - so an Option ticked on the System step afterwards stands; that
		tick is written back to the row (record_component_choices).
		"""
		row = self.recommended_sizing_row()
		if not row:
			return
		before = self.get_doc_before_save()
		previous = next((r for r in (before.get("sizing_options") or []) if r.name == row.name), None) if before else None
		if previous and previous.is_recommended and previous.solar_package == row.solar_package \
				and before.equipment_package == self.equipment_package \
				and previous.get("pricing_option") == row.get("pricing_option") \
				and all(previous.get(field) == row.get(field) for _table, field in COMPONENT_CHOICES):
			return
		# An inverter newly chosen brings the panel its package pairs it with (Pricing Options):
		# the Hoymiles kit its 550 Wp Rayzon, not the default panel of another inverter.
		paired = None
		if not previous or previous.inverter_make != row.inverter_make or previous.solar_package != row.solar_package \
				or previous.get("pricing_option") != row.get("pricing_option"):
			paired = self.paired_panel_row(row)
		for table, field in COMPONENT_CHOICES:
			make = row.get(field)
			rows = self.get(table) or []
			chosen = next((r for r in rows if make and r.get(field) == make), None)
			if table == "panels" and paired is not None:
				chosen = paired
				row.panel_make = paired.panel_make
			if not chosen:
				continue
			for r in rows:
				r.is_option = 0 if r is chosen else 1

	def paired_panel_row(self, row):
		"""The estimate's panel row for the panel the option row's inverter is built with in its
		package (solar_package.inverter_panel), or None when the package pairs none or the
		estimate has no such panel."""
		from a3_sola.solar_crm.doctype.solar_package.solar_package import inverter_panel

		if not (row.solar_package and row.inverter_make):
			return None
		package = frappe.get_cached_doc("Solar Package", row.solar_package)
		combo = combination(package, row.get("pricing_option"))
		if combo:
			# The option is a Pricing Options row: its own panel, whichever wattage of the make.
			module = combo.module
		else:
			matching = [r for r in inverters_for_phase(package, row.connection_type or self.connection_type)
				if r.inverter_make == row.inverter_make]
			inverter = next((r for r in matching if r.is_default), matching[0] if matching else None)
			module = inverter_panel(package, inverter) if inverter else None
		if not module:
			return None
		for r in self.get("panels") or []:
			if module.module_item and r.panel_item == module.module_item:
				return r
		return next((r for r in self.get("panels") or [] if r.panel_make == module.module_make
			and flt(r.panel_capacity_wp) == flt(module.module_wattage)), None)

	def record_component_choices(self):
		"""Write the priced panel, inverter and battery back to the recommended option row,
		where its package offers them, so the row always says what the estimate prices."""
		row = self.recommended_sizing_row()
		if not row or not row.solar_package:
			return
		choices = package_components(row.solar_package, row.connection_type or self.connection_type)
		inverter_before = row.inverter_make
		for table, field in COMPONENT_CHOICES:
			priced = next((r for r in self.get(table) or [] if not r.is_option), None)
			if priced and priced.get(field) in {o["value"] for o in choices[table]}:
				row.set(field, priced.get(field))
		self.record_pricing_option(row)
		if row.inverter_make != inverter_before:
			# The priced options follow the inverter now priced.
			self.seed_option_from_package()

	def record_pricing_option(self, row):
		"""The option row names the package's Pricing Options row the estimate now prices - its
		panel (make and wattage) with its inverter - so a panel or inverter changed on the next
		step keeps the option's name and price right; none when no row prices that pairing."""
		combos = pricing_combinations(row.solar_package, row.connection_type or self.connection_type)
		if not combos:
			return
		inverter = next((r for r in self.get("inverters") or [] if not r.is_option and r.get("in_package")), None)
		panel = next((r for r in self.get("panels") or [] if not r.is_option and r.get("in_package")), None)
		if not (inverter and panel):
			return
		match = next((c for c in combos if c.inverter.inverter_make == inverter.inverter_make
			and c.module.module_make == panel.panel_make
			and flt(c.module.module_wattage) == flt(panel.panel_capacity_wp)), None)
		row.pricing_option = match.name if match else None

	def validate_package_system_type(self):
		"""An On-Grid estimate is built on an On-Grid package, a Hybrid one on a Hybrid package.

		The package brings the kit - a hybrid package its battery and hybrid inverter - and
		its price, so a package of another system type would quote the wrong system.
		"""
		rows = [(row.idx, row.solar_package, row.system_type) for row in self.get("sizing_options") or []]
		if not rows:
			rows = [(None, self.solar_package, self.system_type)]
		problems = []
		for idx, package, system_type in rows:
			if not (package and system_type):
				continue
			package_type = frappe.db.get_value("Solar Package", package, "system_type")
			if package_type and package_type != system_type:
				message = _("package {0} is for {1} systems, but this system is {2}.").format(
					frappe.bold(package), package_type, system_type)
				problems.append(_("Row {0}: {1}").format(idx, message) if idx else message[0].upper() + message[1:])
		if problems:
			frappe.throw("<br>".join(problems), title=_("Package System Type"))

	def default_subsidy_scheme(self):
		"""With subsidy and no scheme chosen - not here, not on the lead - the scheme is the
		default in A3 Sola Settings (PM Surya Ghar), on the estimate and its sizing row."""
		if self.subsidy_option != "With Subsidy" or self.subsidy_scheme:
			return
		scheme = company_default("default_subsidy_scheme", self.company)
		if not scheme:
			return
		self.subsidy_scheme = scheme
		for row in self.get("sizing_options") or []:
			if row.is_recommended and row.subsidy_option == "With Subsidy" and not row.subsidy_scheme:
				row.subsidy_scheme = scheme

	# ------------------------------------------------------------------ subject
	def resolve_subject(self):
		"""An estimate is raised against a lead or against its consumer - one is required.

		Early in the funnel there is no consumer yet: the enquiry has a DISCOM, a category
		and a rough bill, and that is enough to size a system and put a number in front of
		somebody. The consumer arrives with the survey, and with it the sanctioned load and
		the billing cycle. Both cases produce the same figures through the same code; the
		lead-only case simply has fewer constraints to bind against.
		"""
		if self.site_survey and not self.solar_consumer:
			# A survey is of one consumer, so choosing the survey is choosing them.
			self.solar_consumer, survey_lead = frappe.db.get_value(
				"Site Survey", self.site_survey, ["solar_consumer", "lead"]) or (None, None)
			self.lead = self.lead or survey_lead
			# The phase was only ever the field's default until now: the one found on site is the
			# one, else the consumer's.
			self.connection_type = frappe.db.get_value("Site Survey", self.site_survey, "connection_type") or (
				frappe.db.get_value("Solar Consumer", self.solar_consumer, "connection_type") if self.solar_consumer else None
			) or self.connection_type
		if self.solar_consumer and not self.lead:
			# The consumer already knows the enquiry it came from; keep the chain intact.
			self.lead = frappe.db.get_value("Solar Consumer", self.solar_consumer, "lead")
		self.pull_from_lead()
		if self.subsidy_option == "Without Subsidy":
			# An unsubsidised job carries no scheme, so nothing downstream prices one in.
			self.subsidy_scheme = None
		if not (self.lead or self.solar_consumer):
			frappe.throw(
				_("Select a Lead or a Customer for this estimate."),
				frappe.MandatoryError,
				title=_("Nothing to Estimate For"),
			)

	def pull_from_lead(self):
		"""Fill what the lead already knows, so picking a lead is one choice and not five.

		Only into empty fields: a value set on the estimate is a decision somebody made
		here, and re-deriving it from the lead on the next save would quietly undo it.
		"""
		if not self.lead:
			return
		lead = frappe.db.get_value(
			"Lead", self.lead, ["solar_consumer", "subsidy_scheme"], as_dict=True
		)
		if not lead:
			return

		if not self.solar_consumer and lead.solar_consumer:
			self.solar_consumer = lead.solar_consumer
		if not self.subsidy_scheme and lead.subsidy_scheme and self.subsidy_option != "Without Subsidy":
			self.subsidy_scheme = lead.subsidy_scheme

		# The tariff the DISCOM bills this consumer under, from whichever record has one.
		if not self.electricity_tariff:
			self.electricity_tariff = self.tariff_for_subject()

		# The survey, once one has been done for this consumer. The submitted one wins;
		# a draft survey is still being written and should not be quoted against.
		if not self.site_survey and self.solar_consumer:
			surveys = frappe.get_all(
				"Site Survey",
				filters={"solar_consumer": self.solar_consumer, "docstatus": ("<", 2)},
				fields=["name"], order_by="docstatus desc, creation desc", limit=1,
			)
			if surveys:
				self.site_survey = surveys[0].name

	def tariff_for_subject(self):
		"""The electricity tariff to size savings against, or None to leave it unset.

		Tariffs are shared by every company (the regulator sets them, not the installer), so
		the DISCOM's active one is the right one whoever is quoting."""
		discom = None
		if self.solar_consumer:
			discom = frappe.db.get_value("Solar Consumer", self.solar_consumer, "discom")
		if not discom and self.lead:
			discom = frappe.db.get_value("Lead", self.lead, "discom")
		filters = {"is_active": 1} if frappe.get_meta("Electricity Tariff").has_field("is_active") else {}
		if discom and frappe.get_meta("Electricity Tariff").has_field("discom"):
			filters["discom"] = discom
		rows = frappe.get_all("Electricity Tariff", filters=filters, pluck="name",
		                      order_by="modified desc", limit=1)
		if not rows and filters:
			rows = frappe.get_all("Electricity Tariff", pluck="name", order_by="modified desc", limit=1)
		return rows[0] if rows else None

	def subject_context(self):
		"""The sizing inputs, from the consumer where there is one and the lead otherwise.

		Returned as one shape either way, so nothing downstream has to ask which it got.
		A lead carries its consumption per billing cycle rather than per year, and has no
		sanctioned load, so roof area and sanctioned load simply do not bind yet.
		"""
		if self.solar_consumer:
			c = frappe.get_cached_doc("Solar Consumer", self.solar_consumer)
			return frappe._dict(
				annual_consumption_units=flt(c.annual_consumption_units),
				consumer_category=c.consumer_category,
				connection_type=c.connection_type,
				discom=c.discom,
				discom_section=c.discom_section,
				sanctioned_load_kw=flt(c.sanctioned_load_kw),
				billing_frequency=c.billing_frequency,
				tariff_category=c.tariff_category,
			)

		lead = frappe.get_cached_doc("Lead", self.lead)
		cycles = 12 if (lead.get("billing_frequency") or DEFAULT_BILLING_FREQUENCY) == "Monthly" else 6
		return frappe._dict(
			annual_consumption_units=flt(lead.get("approx_consumption_units")) * cycles,
			consumer_category=lead.get("consumer_category"),
			connection_type=lead.get("connection_type"),
			discom=lead.get("discom"),
			discom_section=lead.get("discom_section"),
			# A lead has no sanctioned load on record, so that constraint does not bind.
			sanctioned_load_kw=0.0,
			billing_frequency=DEFAULT_BILLING_FREQUENCY,
			# A lead records no tariff category; it arrives with the consumer.
			tariff_category=None,
		)

	# ------------------------------------------------------------------ context
	def load_context(self):
		self.subject = self.subject_context()
		self.survey = frappe.get_cached_doc("Site Survey", self.site_survey) if self.site_survey else None
		self.annual_consumption_units = flt(self.subject.annual_consumption_units)
		self.consumer_category = self.subject.consumer_category
		if not self.get("building_type"):
			self.building_type = BUILDING_BY_CATEGORY.get(self.consumer_category or "")
		self.tariff_category = self.subject.tariff_category
		# The Electricity Tariff asked for is the consumer's KSEB code unless one was chosen.
		if not self.tariff_code:
			self.tariff_code = kseb_code(self.tariff_category)
		if not self.connection_type:
			# The phase the surveyor found on site, else the one on record.
			self.connection_type = (self.survey.get("connection_type") if self.survey else None) or self.subject.connection_type
		if not self.specific_yield:
			override = 0.0
			if self.subject.discom_section:
				override = flt(
					frappe.db.get_value("DISCOM Section", self.subject.discom_section, "specific_yield_override")
				)
			self.specific_yield = override or get_float("default_specific_yield", 1500.0)
		self.average_shading_percent = flt(self.survey.average_shading_percent) if self.survey else 0.0
		if not self.roof_type:
			self.roof_type = (self.survey.get("roof_type") if self.survey else None) or (
				frappe.db.get_value("Solar Consumer", self.solar_consumer, "roof_type") if self.solar_consumer else None
			)

	# ------------------------------------------------------------------ sizing
	def compute_sizing(self):
		"""Constrain to the lower of consumption, roof and sanctioned load; name the binder."""
		# The roof's usable kW from its segments, else what the surveyor put down as installable.
		roof_kw = (flt(self.survey.total_usable_kw) or flt(self.survey.get("capacity_installable_kw"))) if self.survey else 0.0
		sanctioned_kw = flt(self.subject.sanctioned_load_kw)

		sizing = calculations.recommend_capacity(
			self.annual_consumption_units, roof_kw, sanctioned_kw, self.specific_yield
		)
		self.consumption_based_capacity_kw = sizing["consumption_kw"]
		self.roof_limited_capacity_kw = sizing["roof_kw"]
		self.sanctioned_load_capacity_kw = sizing["sanctioned_kw"]
		self.recommended_capacity_kw = sizing["recommended_kw"]
		self.binding_constraint = sizing["binding_constraint"]

		if self.binding_constraint and not self.flags.in_test:
			frappe.msgprint(
				_("Sizing is bound by {0} at {1} kW.").format(
					frappe.bold(self.binding_constraint), self.recommended_capacity_kw
				),
				indicator="blue",
				alert=True,
			)

		if flt(self.override_capacity_kw):
			if roof_kw and flt(self.override_capacity_kw) > roof_kw:
				frappe.throw(
					_("Override of {0} kW exceeds the usable roof capacity of {1} kW from survey {2}.").format(
						self.override_capacity_kw, roof_kw, self.site_survey
					),
					title=_("Override Exceeds Roof"),
				)
			if sanctioned_kw and flt(self.override_capacity_kw) > sanctioned_kw:
				frappe.msgprint(
					_("Override of {0} kW exceeds the sanctioned load of {1} kW. A load enhancement will be required.").format(
						self.override_capacity_kw, sanctioned_kw
					),
					title=_("Above Sanctioned Load"),
					indicator="orange",
				)
			self.final_capacity_kw = flt(self.override_capacity_kw, 3)
		else:
			self.final_capacity_kw = self.recommended_capacity_kw

	# ------------------------------------------------------------------ options
	def fill_add_ons_from_package(self):
		"""The package's optional add-ons, offered beside the system and printed in the
		proposal - never priced. Copied when the estimate is first made on a package and
		whenever it moves to another; between those, rows changed or removed stay as left."""
		if not self.solar_package:
			return
		before = self.get_doc_before_save()
		moved = before is not None and before.get("solar_package") != self.solar_package
		if not moved and (before is not None or not self.is_new() or self.get("optional_add_ons")):
			return
		package = frappe.get_cached_doc("Solar Package", self.solar_package)
		module = default_module(package)
		self.set("optional_add_ons", [])
		for r in package.get("optional_add_ons") or []:
			row = {"add_on_type": r.add_on_type or "Other", "item_group": r.get("item_group"), "item_code": r.get("item_code"),
				"item": r.item, "rate": r.amount, "is_option": 1}
			if r.add_on_type == "Extra Panel" and module:
				# As many more of the package's own panel as it says, at its rate a panel.
				count = cint(r.get("qty")) or 1
				row.update({"panel_capacity_wp": module.module_wattage, "panel_make": module.module_make,
					"panel_count": count, "rate": flt(r.amount) / count})
			elif flt(r.get("rate")) and cint(r.get("qty")) > 1:
				row.update({"panel_count": cint(r.qty), "rate": flt(r.rate)})
			self.append("optional_add_ons", row)

	def compute_add_ons(self):
		"""Each add-on's count and amount: its quantity (one if not said) at its rate. An add-on
		chosen as an Item takes its group and, left blank, its description, and is an Extra Panel
		when the Item is a module. A panel make brings its variant and DCR type, as on a Solar
		Panel row; an Extra Panel left unnamed is named from its panel."""
		for row in self.get("optional_add_ons") or []:
			if row.get("item_code"):
				item = frappe.db.get_value("Item", row.item_code, ["item_group", "item_name"], as_dict=True)
				if item:
					row.item_group = item.item_group
					if not (row.item or "").strip():
						row.item = package_bom_tables.item_text(row.item_code)
					if _is_module_group(item.item_group):
						row.add_on_type = "Extra Panel"
						if not flt(row.panel_capacity_wp):
							row.panel_capacity_wp = panel_item_values(item.item_name or row.item_code)["wp"] or None
					elif row.add_on_type == "Extra Panel":
						row.add_on_type = "Other"
			if row.panel_make:
				make = frappe.db.get_value("Component Make", row.panel_make, ["technology", "is_dcr"], as_dict=True)
				if make:
					row.panel_variant = row.panel_variant or make.technology
					row.panel_type = row.panel_type or panel_item_type(row.get("item_code")) or ("DCR" if make.is_dcr else "Non-DCR")
				mismatch = make_mismatch(row.panel_make, row.panel_variant)
				if mismatch:
					frappe.throw(_("Optional add-on row {0}: {1}").format(row.idx, mismatch), title=_("Panel Make Mismatch"))
			row.nos = cint(row.panel_count) or 1
			row.amount = flt(row.nos * flt(row.rate), 2)
			if row.add_on_type == "Extra Panel" and not (row.item or "").strip() and flt(row.panel_capacity_wp):
				row.item = "Supply and Installation of {0}X{1:g}Wp Solar Panel".format(row.nos, flt(row.panel_capacity_wp))

	# ------------------------------------------------------------------ BOM tables
	def package_inverter(self, package):
		"""The package's inverter option this estimate is built on: the priced inverter's, by the
		model the package prices it on, else by its make."""
		priced = (next((r for r in self.get("inverters") or [] if not r.is_option and r.get("in_package")), None)
			or next((r for r in self.get("inverters") or [] if not r.is_option), None))
		if not priced:
			return None
		rows = inverters_for_phase(package, self.connection_type) or options(package, "inverters")
		return (
			next((r for r in rows if priced.get("package_model") and r.get("inverter_model") == priced.package_model), None)
			or next((r for r in rows if r.inverter_make == priced.inverter_make), None)
		)

	def bom_used_items(self, package):
		"""The Items this estimate uses, which its package's BOM rows may depend on: the package
		inverter it is built on, its priced panel and batteries (else the package's as quoted),
		the package's balance of system as quoted, and its own KSEB, mounting and installation
		rows' Items."""
		inverter = self.package_inverter(package)
		used = {inverter.inverter_item} if inverter and inverter.inverter_item else set()
		for field, item_field, package_table, package_field in (("panels", "panel_item", "modules", "module_item"),
				("batteries", "battery_item", "batteries", "battery_item")):
			own = {r.get(item_field) for r in self.get(field) or [] if r.get(item_field) and not r.is_option}
			used |= own or {r.get(package_field) for r in package_items.quoted_rows(package, package_table) if r.get(package_field)}
		used |= {r.item for r in package_items.quoted_rows(package, "system_items") if r.item}
		for field, item_field in (("kseb_expenses", "particulars"), ("mounting_expenses", "item"), ("installation_expenses", "item")):
			used |= {r.get(item_field) for r in self.get(field) or [] if r.get(item_field)}
		return used

	def bom_basis_for(self, package, used=None):
		"""What the BOM tables are copied for: the package, and which of the Items its rows depend
		on the estimate uses - shortened, as there may be many."""
		used = self.bom_used_items(package) if used is None else used
		depended = {item for _field, source, _label in ESTIMATE_BOMS for row in package.get(source) or []
			for item in package_bom_tables.depends_on(row)}
		relevant = "\n".join(sorted(used & depended))
		return "{0}|{1}".format(self.solar_package, hashlib.sha1(relevant.encode()).hexdigest()[:12] if relevant else "")

	def fill_boms_from_package(self):
		"""The package's Material BOM, Structure BOMs and Expenses, as the estimate's own tables:
		the rows that depend on none of the package's Items, and those that depend on one the
		estimate uses (api/package_bom_tables.applies). Copied again only when the package, or
		which of those Items the estimate uses, changes, so rows changed by hand stay as left -
		as the balance of system is. A package with none of these rows copies nothing and leaves
		the basis open, so the rows it is given later still reach the estimate.

		Where the estimate's roof type has a structure BOM for its panel capacity (Roof Type >
		Structure BOMs, api/structure_bom), that BOM's lines are the Structure rows instead of the
		package's: the roof decides what the structure is built from. A change of roof type, or of
		size into another BOM's range, copies them again."""
		from a3_sola.api import structure_bom

		package = frappe.get_cached_doc("Solar Package", self.solar_package) \
			if self.solar_package and frappe.db.exists("Solar Package", self.solar_package) else None
		roof_bom = structure_bom.roof_bom(self.roof_type, self.panel_capacity_kwp() or flt(self.final_capacity_kw)) \
			if self.roof_type else None
		if not (package or roof_bom):
			return
		used = self.bom_used_items(package) if package else set()
		# A switch between a string and a micro inverter copies them again: a micro one has no DCDB.
		basis = (self.bom_basis_for(package, used) if package else "") + self.micro_basis() \
			+ ("|roof:{0}".format(roof_bom) if roof_bom else "")
		if basis == self.get("bom_basis"):
			return
		rows = package_bom_rows(package, used) if package else {field: [] for field, _source, _label in ESTIMATE_BOMS}
		if roof_bom:
			rows["structure_bom"] = structure_bom.estimate_rows(roof_bom)
		rows = without_dcdb(rows, self)
		if not any(rows.values()):
			if self.get("bom_basis"):
				# Moved to a package (or to Items) with none: what was copied goes.
				for field, _source, _label in ESTIMATE_BOMS:
					self.set(field, [])
			self.bom_basis = None
			return
		for field, _source, _label in ESTIMATE_BOMS:
			self.set(field, [])
			for values in rows[field]:
				self.append(field, values)
		self.bom_basis = basis

	def open_kits(self):
		"""A Product Bundle or an Item with a BOM added to Materials, Structure or Expenses is
		replaced by its items, each priced at its selling price and saying what it came from - as
		on the package (api/package_kits)."""
		from a3_sola.api import package_kits

		package_kits.open_up(self, package_kits.ESTIMATE_TABLES)

	def compute_boms(self):
		"""Each BOM row's category, UOM and description from its Item (where the row has none),
		and its amount: quantity times rate."""
		for field, _source, label in ESTIMATE_BOMS:
			for row in self.get(field) or []:
				if not row.item:
					continue
				if flt(row.qty) <= 0:
					frappe.throw(_("Row {0} of {1}: the quantity of {2} must be more than 0.").format(
						row.idx, _(label), frappe.bold(row.item)), title=_("Wrong Quantity"))
				item = frappe.db.get_value("Item", row.item, ["item_group", "stock_uom"], as_dict=True) or {}
				row.category = item.get("item_group") or row.category
				row.uom = row.uom or item.get("stock_uom")
				if not (row.get("description") or "").strip():
					row.description = package_bom_tables.item_text(row.item)
				row.amount = flt(flt(row.qty) * flt(row.rate), 2)

	def fill_from_package(self):
		"""Start the System & Options tables from the chosen package's default kit.

		Picking a package on the details step is picking its panels and inverter, so the
		system step should open with them in place rather than empty. Done once per package
		choice - `equipment_package` remembers which package the tables were filled from -
		so rows changed or removed afterwards stay as left, and choosing a different package
		replaces them with that package's kit. Counts and amounts are then worked out as for
		any typed row; the panel and inverter counts are the package's.
		"""
		if not self.solar_package or self.equipment_package == self.solar_package:
			return
		package = frappe.get_cached_doc("Solar Package", self.solar_package)

		def make_of(name):
			if not name:
				return None
			return frappe.db.get_value("Component Make", name, ["technology", "is_dcr"], as_dict=True)

		# The default panel priced, and every other panel the package offers as an Option.
		self.set("panels", [])
		for values, _suffix in package_panel_rows(package):
			self.append("panels", values)

		# The package's default inverter for this connection, else the first of its phase.
		matching = inverters_for_phase(package, self.connection_type)
		flagged = self.flags.get("recommend_inverter_make")
		inverter = (
			next((row for row in matching if flagged and row.inverter_make == flagged), None)
			or next((row for row in matching if row.is_default), None)
			or (matching[0] if matching else None)
		)
		inverter_make = make_of(inverter.inverter_make) if inverter else None
		self.set("inverters", [])
		# The chosen inverter priced, then the package's other inverters for this connection
		# as Options - shown beside it, not priced.
		for row in ([inverter] if inverter else []) + [r for r in matching if r is not inverter]:
			row_make = make_of(row.inverter_make)
			if not (row_make and row_make.technology and flt(row.inverter_capacity_kw)):
				continue
			self.append("inverters", {
				"inverter_type": row_make.technology,
				"inverter_capacity_kw": row.inverter_capacity_kw,
				"inverter_count": cint(row.inverter_count) or None,
				"inverter_phase": inverter_phase(package, row) or None,
				"inverter_make": row.inverter_make,
				"specification": row.inverter_specification or None,
				**model_values(row),
				"is_option": 0 if row is inverter else 1,
				"in_package": 1,
			})

		if self.system_type in ("Off-Grid", "Hybrid"):
			self.set("batteries", [])
			for row in package.get("batteries") or []:
				values = row.as_dict()
				for key in ("name", "parent", "parentfield", "parenttype", "idx", "doctype", "owner", "creation", "modified", "modified_by", "docstatus"):
					values.pop(key, None)
				self.append("batteries", {**values, "in_package": 1})

		# The balance of system follows the inverter it is filled for, below.
		self.bos_basis = None
		self.equipment_package = self.solar_package

	def compute_panels(self):
		"""Panels needed to reach the proposed size, always rounded up (18.15 is 19), unless
		the row says how many."""
		for row in self.get("panels"):
			mismatch = make_mismatch(row.panel_make, row.panel_variant)
			if mismatch:
				frappe.throw(
					_("Solar panel row {0}: {1}").format(row.idx, mismatch), title=_("Panel Make Mismatch")
				)
			if not row.panel_type:
				row.panel_type = panel_item_type(row.get("panel_item"))
			if row.panel_make and not row.panel_type:
				is_dcr = frappe.db.get_value("Component Make", row.panel_make, "is_dcr")
				row.panel_type = "DCR" if is_dcr else "Non-DCR"
			# A count typed on the row stands; otherwise enough panels to reach the proposed size.
			row.nos = cint(row.panel_count) or unit_count(flt(self.final_capacity_kw) * 1000, row.panel_capacity_wp)
			row.total_capacity_kwp = flt(cint(row.nos) * flt(row.panel_capacity_wp) / 1000, 3)
		# The system proposed is the panels designed in - six 550 Wp panels are 3.3 kW, whatever
		# the sizing recommended - and everything after (inverters, generation, fees, subsidy,
		# the proposal and quotation) is worked out for that. The recommendation stays as it was.
		if self.panel_capacity_kwp():
			self.final_capacity_kw = self.panel_capacity_kwp()

	def apply_inverter_models(self):
		"""A row on a price-list model takes its make, size, phase and count from it.

		A model of another make than the row's was left behind by a make changed on the row:
		the make stands and the model goes. A micro inverter kit, or a model other than the
		package's, prints as the model says.
		"""
		before = self.get_doc_before_save()
		was = {r.name: (r.get("inverter_model"), cint(r.get("with_optimizer"))) for r in (before.get("inverters") if before else [])}
		for row in self.get("inverters"):
			if row.name in was and was[row.name] != (row.get("inverter_model"), cint(row.get("with_optimizer"))):
				# Another model, or its optimizer taken or dropped: priced afresh from the list.
				row.rate = 0
			model = inverter_model.details(row.get("inverter_model"))
			if model and row.inverter_make and model.inverter_make != row.inverter_make:
				model = None
			if not model:
				row.inverter_model, row.with_optimizer = None, 0
				continue
			if not model.optimizer_model:
				row.with_optimizer = 0
			inverter_model.fill_row(row, model.name, None)
			if model.kit_includes or row.inverter_model != row.package_model:
				row.specification = inverter_model.specification(model.name)

	def inverter_warranty_years(self, make, package=None):
		"""The warranty of the inverter of this make on the estimate: its model's, else the make's."""
		rows = [r for r in self.get("inverters") or [] if r.inverter_make == make and r.get("inverter_model")]
		row = next((r for r in rows if package and (r.option_key or "").startswith(package + "|")), None) \
			or next((r for r in rows if not r.is_option), None) or (rows[0] if rows else None)
		if row:
			return cint(frappe.db.get_value("Inverter Model", row.inverter_model, "warranty_years"))
		return cint(frappe.db.get_value("Component Make", make, "product_warranty_years"))

	def warranty_extension_from_model(self):
		"""A Warranty Extension someone added takes the priced inverter model's: its years and
		rate. None is added of its own accord - add-ons are entered when wanted - and a row is
		left as it is where the model has no extension, or there is no model."""
		priced = next((r for r in self.get("inverters") or [] if not r.is_option and r.get("inverter_model")), None)
		if not priced:
			return
		offer = inverter_model.extension(priced.inverter_model)
		rows = [r for r in self.get("optional_add_ons") or [] if r.add_on_type == "Warranty Extension"]
		if not (offer and rows):
			return
		row = rows[0]
		row.item, row.rate = offer
		row.nos = cint(row.panel_count) or 1
		row.amount = flt(row.nos * flt(row.rate), 2)

	def compute_inverters(self):
		"""Inverters to carry the panels, sized and phased within the limits in settings.

		A row without a count is counted against the whole array: total panel capacity over
		the row's capacity, rounded up. The inverters together must then sit between the min
		and max factor of the panel capacity, and each inverter's phase must suit the
		consumer's connection.
		"""
		if not self.get("inverters"):
			return
		panel_kwp = self.panel_capacity_kwp()
		min_factor = get_float("inverter_min_capacity_factor", 0.85)
		max_factor = get_float("inverter_max_capacity_factor", 2.0)
		phase_limit = get_float("single_phase_inverter_max_kw", 5.0)

		problems = []
		for row in self.inverters:
			# A count typed on the row (or carried from the package) stands.
			row.nos = cint(row.inverter_count) or unit_count(panel_kwp, row.inverter_capacity_kw)
			row.total_capacity_kw = flt(cint(row.nos) * flt(row.inverter_capacity_kw), 3)
			# The phase limit is per inverter: 7 x 1 kW micros are seven small units.
			unit_kw = flt(row.inverter_capacity_kw)
			if not row.inverter_phase:
				above = unit_kw > phase_limit
				row.inverter_phase = "Three Phase" if self.connection_type == "Three Phase" and above else "Single Phase"

			mismatch = make_mismatch(row.inverter_make, row.inverter_type)
			if mismatch:
				problems.append(_("Row {0}: {1}").format(row.idx, mismatch))


			if self.connection_type == "Single Phase":
				if row.inverter_phase != "Single Phase":
					problems.append(_("Row {0}: a single phase user needs a single phase inverter.").format(row.idx))
				if unit_kw > phase_limit:
					problems.append(
						_("Row {0}: a single phase user is allowed inverters up to {1} kW; this is {2} kW.").format(
							row.idx, phase_limit, unit_kw
						)
					)
			elif self.connection_type == "Three Phase":
				if unit_kw > phase_limit and row.inverter_phase != "Three Phase":
					problems.append(
						_("Row {0}: an inverter above {1} kW for a three phase user must be three phase.").format(
							row.idx, phase_limit
						)
					)

		# The inverters together carry the panels together: rows are parts of one system.
		if panel_kwp:
			total_kw = flt(sum(flt(r.total_capacity_kw) for r in self.inverters if not r.is_option), 3)
			low, high = flt(panel_kwp * min_factor, 3), flt(panel_kwp * max_factor, 3)
			# A hybrid or off-grid inverter also carries the battery's backup load, so it may be
			# sized well above the panels (the price list's 5 kWp / 10 kW hybrid): no ceiling.
			battery_backed = self.system_type in ("Hybrid", "Off-Grid")
			if not (low <= total_kw and (battery_backed or total_kw <= high)):
				message = (_("{0} kW of inverters in all is below the {1} kW needed for {2} kWp of panels.").format(
					"{0:g}".format(total_kw), low, panel_kwp) if battery_backed else
					_("{0} kW of inverters in all is outside {1} to {2} kW for {3} kWp of panels.").format(
					"{0:g}".format(total_kw), low, high, panel_kwp))
				if any(r.is_option for r in self.get("panels")) or any(r.is_option for r in self.inverters):
					# Marking rows as Options is choosing what to price, not designing the
					# system; the person is told, and decides.
					self.warn(message + " " + _("Check the rows marked as Options."), _("Inverter Sizing"))
				else:
					problems.append(message)

		if problems:
			frappe.throw("<br>".join(problems), title=_("Inverter Sizing"))

	def keep_one_priced(self):
		"""One panel, one inverter and one battery row is priced; the rest are Options.

		A row just made priced - its Option unticked, or a priced row added - is the one,
		and every other row of its table becomes an Option (shown, not priced). Rows that
		were all priced before this rule are left until one of them is next changed.
		"""
		# A new estimate has no before-state, unless the portal set one while working on it
		# unsaved (api/portal_estimate), which is then what "just made priced" is told by.
		before = self.get_doc_before_save()
		for table in ("panels", "inverters", "batteries"):
			rows = self.get(table) or []
			priced = [row for row in rows if not row.is_option]
			if len(priced) <= 1:
				continue
			was_option = {row.name: cint(row.is_option) for row in (before.get(table) if before else [])}
			newly = [row for row in priced if row.name not in was_option or was_option[row.name]]
			if not newly:
				continue
			keep = newly[-1]
			for row in rows:
				if row is not keep:
					row.is_option = 1

	def validate_priced_equipment(self):
		"""At least one panel and one inverter - and one battery where the system has them -
		must be priced: a table whose every row is an Option offers alternatives to nothing."""
		tables = [("panels", _("solar panel")), ("inverters", _("inverter"))]
		if self.system_type in ("Off-Grid", "Hybrid"):
			tables.append(("batteries", _("battery")))
		missing = [noun for table, noun in tables
			if self.get(table) and all(row.is_option for row in self.get(table))]
		if missing:
			frappe.throw(
				_("Keep at least one {0} priced: untick Option on one of them.").format(_(" and one ").join(missing)),
				title=_("Nothing Priced"),
			)

	def warn(self, message, title):
		"""Tell the person without stopping the save: on the desk as a message, and on the
		portal in what the page is sent back."""
		self.flags.setdefault("warnings", []).append(message)
		if not self.flags.in_test:
			frappe.msgprint(message, title=title, indicator="orange")

	def panel_capacity_kwp(self):
		"""Total capacity of the panels designed in, in kWp."""
		return flt(sum(flt(row.total_capacity_kwp) for row in self.get("panels") if not row.is_option), 3)

	def inverter_capacity_kw(self):
		"""Total capacity of all the inverters designed in: the rows are parts of one system."""
		return flt(sum(flt(row.total_capacity_kw) for row in self.get("inverters") if not row.is_option), 3)

	def compute_batteries(self):
		"""Batteries belong to off-grid and hybrid systems only; the count is typed."""
		if not self.get("batteries"):
			return
		if self.system_type not in ("Off-Grid", "Hybrid"):
			# The section is hidden for On-Grid, so rows left behind would be invisible.
			self.set("batteries", [])
			frappe.msgprint(
				_("Batteries removed: they apply only to Off-Grid and Hybrid systems."),
				title=_("Battery"),
				indicator="orange",
			)
			return
		for row in self.batteries:
			mismatch = make_mismatch(row.battery_make, row.battery_variant)
			if mismatch:
				frappe.throw(_("Battery row {0}: {1}").format(row.idx, mismatch), title=_("Battery Make Mismatch"))
			if not row.battery_phase:
				row.battery_phase = self.connection_type or "Single Phase"
			row.total_energy_kwh = flt(
				flt(row.battery_voltage) * flt(row.battery_capacity_ah) * cint(row.nos) / 1000, 3
			)

	def compute_balance_of_system(self):
		"""Copy the Balance of System Package for the first inverter's type and capacity.

		The package is the one whose inverter capacity band holds this design's inverter
		capacity (the first inverter row's units times its kW), so a 3 kW and a 10 kW job get
		the cables, DB and earthing sized for each. Refilled only when the package or the
		inverter phase changes, so edits made here to specifications or numbers survive every
		other save. The Solar Energy Meter row taken is the one of the inverter's phase.
		"""
		inverter = next((row for row in self.get("inverters") if row.inverter_type), None)
		if not inverter:
			return
		if self.solar_package and default_system_items(self.solar_package):
			# The package's own boards, cables, meter and earthing: what its price includes.
			self.fill_bos_from_solar_package(inverter)
			return
		capacity = flt(inverter.total_capacity_kw) or flt(inverter.inverter_capacity_kw)
		package = package_for(inverter.inverter_type, self.company, capacity)
		if not package and self.solar_package:
			# No package for this inverter capacity: the chosen solar package's own balance
			# of system is the next best answer, and better than an empty section.
			self.fill_bos_from_solar_package(inverter)
			return
		if not package:
			self.bos_package = None
			self.bos_basis = None
			self.set("bos_items", [])
			if not self.flags.in_test:
				frappe.msgprint(
					_("No active Balance of System Package for inverter type {0} at {1} kW.").format(
						frappe.bold(technology_name(inverter.inverter_type)), "{0:g}".format(capacity)
					),
					title=_("Balance of System"),
					indicator="orange",
				)
			return

		basis = f"{package}|{inverter.inverter_phase or ''}{self.micro_basis()}"
		if basis == self.bos_basis and self.get("bos_items"):
			return
		self.bos_package = package
		self.bos_basis = basis
		self.set("bos_items", [])
		for item in frappe.get_doc("Balance of System Package", package).items:
			if item.phase and item.phase != inverter.inverter_phase:
				continue
			self.append(
				"bos_items",
				{
					"item": item.item,
					"phase": item.phase,
					"specification": item.specification,
					"make": item.make,
					"numbers": item.numbers,
				},
			)

	def micro_basis(self):
		"""Part of the BOS basis: a switch between a string and a micro inverter refills the
		balance of system, so a string design gets back the DCDB a micro one goes without."""
		from a3_sola.api.microinverter import uses_microinverter

		return "|micro" if uses_microinverter(self) else ""

	def no_dcdb_for_microinverter(self):
		"""A micro-inverter design has no DCDB: its count is 0, whatever the package says."""
		from a3_sola.api.microinverter import is_dcdb, uses_microinverter

		if not uses_microinverter(self):
			return
		for row in self.get("bos_items") or []:
			if is_dcdb(row.item):
				row.numbers = 0

	def fill_bos_from_solar_package(self, inverter):
		"""The solar package's default balance-of-system parts, one per type, as BOS rows.

		Refilled, like the BOS package, only when its basis changes, so edits survive saves.
		"""
		basis = f"solar-package:{self.solar_package}|{inverter.inverter_phase or ''}{self.micro_basis()}"
		if basis == self.bos_basis and self.get("bos_items"):
			return
		options = frappe.get_meta("Design Estimate BOS Item").get_field("item").options or ""
		allowed = {o for o in options.split("\n") if o}
		self.bos_package = None
		self.bos_basis = basis
		self.set("bos_items", [])
		for item, row in default_system_items(self.solar_package).items():
			if item not in allowed:
				continue
			self.append("bos_items", {
				"item": item,
				"phase": (inverter.inverter_phase or self.connection_type) if item == "Solar Energy Meter" else None,
				"specification": row.specification,
				"make": row.make,
				"numbers": row.qty,
				"in_package": 1,
			})

	def price_equipment(self):
		"""Each equipment row's amount is its rate times its count.

		A row with no rate of its own is priced from the backend: a panel at the solar
		package's rate for that module, an inverter at the package's rate for that inverter,
		a balance-of-system part at its Balance of System Package's rate. A rate typed on
		the row is the row's and is kept; clearing it brings the backend price back.
		"""
		self.price_rows_from_backend()
		for table, count in EQUIPMENT_COUNT.items():
			for row in self.get(table):
				if self.included(row):
					# Covered by the package price (the Package line), not priced on its own.
					row.rate = 0
				row.amount = flt(flt(row.rate) * flt(row.get(count)), 2)

	def included(self, row):
		"""Whether a row is part of the solar package, so the package price covers it."""
		return bool(self.solar_package and row.get("in_package"))

	def package_price(self):
		"""What the solar package costs as this estimate builds it: the package's pricing option
		for the inverter priced here, on the panel and with the battery priced here (the inverter's
		own panel and battery when the package prices no other), else the package's own cost."""
		if not self.solar_package or not frappe.db.exists("Solar Package", self.solar_package):
			return 0.0
		package = frappe.get_doc("Solar Package", self.solar_package)
		priced = next((r for r in self.get("inverters") or [] if not r.is_option and r.get("in_package")), None)
		if priced:
			rows = inverters_for_phase(package, self.connection_type) or options(package, "inverters")
			match = (
				next((r for r in rows if priced.package_model and r.get("inverter_model") == priced.package_model), None)
				or next((r for r in rows if r.inverter_make == priced.inverter_make), None)
			)
			if match:
				panel = next((r.get("specification") for r in self.get("panels") or [] if not r.is_option and r.get("in_package")), None)
				battery = next((r for r in self.get("batteries") or [] if not r.is_option and r.get("in_package")), None)
				option = pricing_option(package, match, panel=panel, battery=battery)
				cost = flt(option.cost) if option else flt(match.cost)
				if cost:
					return cost + model_difference(priced)
		return package_cost(package) + (model_difference(priced) if priced else 0.0)

	def price_rows_from_backend(self):
		# Read fresh, not from the cache: these are prices, and a stale copy prices wrongly.
		package = frappe.get_doc("Solar Package", self.solar_package) if self.solar_package else None
		if package:
			modules = options(package, "modules")
			for row in self.get("panels"):
				if flt(row.rate) or self.included(row):
					continue
				match = (
					next((m for m in modules if m.module_make == row.panel_make
						and flt(m.module_wattage) == flt(row.panel_capacity_wp)), None)
					or next((m for m in modules if m.module_make == row.panel_make), None)
				)
				# A kit's rate for one panel takes in its parts (option_unit_rate).
				if match and option_unit_rate(package, "modules", match):
					row.rate = option_unit_rate(package, "modules", match)
			inverters = options(package, "inverters")
			for row in self.get("inverters"):
				if flt(row.rate) or self.included(row):
					continue
				if row.get("inverter_model"):
					row.rate = flt(inverter_model.price(row.inverter_model, row.with_optimizer) / (cint(row.nos) or 1), 2)
					continue
				same_make = [i for i in inverters if i.inverter_make == row.inverter_make]
				match = (
					next((i for i in same_make if flt(i.inverter_capacity_kw) == flt(row.inverter_capacity_kw)
						and (not row.inverter_phase or inverter_phase(package, i) == row.inverter_phase)), None)
					or next((i for i in same_make if flt(i.inverter_capacity_kw) == flt(row.inverter_capacity_kw)), None)
				)
				if match and option_unit_rate(package, "inverters", match):
					row.rate = option_unit_rate(package, "inverters", match)

		bos_rates = {}
		if self.bos_package and frappe.db.exists("Balance of System Package", self.bos_package):
			for item in frappe.get_cached_doc("Balance of System Package", self.bos_package).items:
				if flt(item.rate):
					bos_rates.setdefault((item.item, item.phase or ""), flt(item.rate))
		elif package:
			# Filled from the solar package's own parts: their cost is the line's, per its qty.
			for item, part in default_system_items(package).items():
				if flt(part.cost):
					bos_rates[(item, "")] = flt(part.cost) / (flt(part.qty) or 1)
		for row in self.get("bos_items"):
			if flt(row.rate) or self.included(row):
				continue
			rate = bos_rates.get((row.item, row.phase or "")) or bos_rates.get((row.item, ""))
			if rate:
				row.rate = rate
		self.price_panels_from_list()

	def price_panels_from_list(self):
		"""A panel row the package rates leave at 0 - and no package covers - is priced at its
		panel's selling price: its own Panel Item's, else Wp x rate per watt from the panel list
		(api/structure_bom)."""
		from a3_sola.api.catalogue import selling_price_list
		from a3_sola.api.structure_bom import panel_rate

		price_list = selling_price_list(self.get("company"))
		for row in self.get("panels"):
			if flt(row.rate) or self.included(row) or not (row.panel_make and flt(row.panel_capacity_wp)):
				continue
			# The row's own Item's selling price, else the panel list's for its make and Wp.
			own = flt(frappe.db.get_value("Item Price", {"item_code": row.panel_item, "price_list": price_list},
				"price_list_rate")) if row.get("panel_item") else 0
			make = frappe.db.get_value("Component Make", row.panel_make, "make_name")
			row.rate = own or panel_rate(make, flt(row.panel_capacity_wp), row.panel_type != "Non-DCR", row.panel_variant,
				self.get("company"))

	def commercials(self):
		"""Each System & Options table's total, the tax on them and the total, and the KSEB fees.

		The additional structure, cable and special discount raised against the estimate
		follow its own tables, the discount taken off. Tax is the Estimate GST % in A3 Sola
		Settings. The KSEB fees are not in the lines or the total: they are paid over and above
		it (a reimbursement, as the quotation and the proposal's cost table have them), and
		are returned on their own as `kseb_amount`.
		"""
		# A panel, inverter or battery marked as an option is an alternative offered
		# beside the system, not part of it: shown, not priced.
		lines = []
		if self.solar_package:
			# The package at its price-list price; its own panels, inverter, battery, boards,
			# mounting and installation are in it, so the lines below price only what is added.
			make = next((frappe.db.get_value("Component Make", r.inverter_make, "make_name")
				for r in self.get("inverters") or [] if r.get("in_package") and not r.is_option and r.inverter_make), None)
			name = frappe.db.get_value("Solar Package", self.solar_package, "package_name") or self.solar_package
			lines.append({"key": "package", "label": " - ".join(p for p in (name, make) if p), "amount": flt(self.package_price(), 2)})
		lines += [
			{"key": table, "label": label,
			 "amount": flt(sum(flt(row.amount) for row in self.get(table) if not row.get("is_option")), 2)}
			for table, label in COMMERCIAL_LINES
			if table != "batteries" or self.get("batteries")
		]
		if self.solar_package:
			# The package's price is the system's: its panels, inverter, battery, boards, mounting
			# and installation are in it, so those tables have no line of their own unless something
			# beyond the package is charged on them. The KSEB fees are always over and above it.
			lines = [line for line in lines if line["key"] == "package" or flt(line["amount"])]
		# An add-on is offered beside the system; one taken (not an Option) is charged.
		add_ons = flt(sum(flt(row.amount) for row in self.get("optional_add_ons") or [] if not row.is_option), 2)
		if add_ons:
			lines.append({"key": "optional_add_ons", "label": "Optional Add-ons", "amount": add_ons})
		lines += [
			{"key": key, "label": doctype, "amount": self.linked_charge(doctype) * sign or 0.0}
			for key, doctype, sign in LINKED_CHARGES
		]
		# The Extra Amount is in the system's price, not a line of its own (extra_amount_value).
		extra = self.extra_amount_value()
		if extra:
			into = next((line for line in lines if line["key"] == "package"), None) \
				or next((line for line in lines if line["key"] != "kseb_expenses"), None)
			if into:
				into["amount"] = flt(flt(into["amount"]) + extra, 2)
			else:
				lines.insert(0, {"key": "package", "label": _("Solar Power System"), "amount": flt(extra, 2)})
		# The KSEB fees are paid besides the total: taken out of the lines, kept on their own.
		kseb_amount = flt(sum(line["amount"] for line in lines if line["key"] == "kseb_expenses"), 2)
		lines = [line for line in lines if line["key"] != "kseb_expenses"]
		subtotal = flt(sum(line["amount"] for line in lines), 2)
		gst_percent = get_float("estimate_gst_percent", 0.0)
		gst_amount = flt(subtotal * gst_percent / 100, 2)
		# A package set to include them adds the KSEB fees to the total, after GST (none on them).
		included = flt(kseb_amount if self.kseb_in_price() else 0, 2)
		return {
			"lines": lines,
			"subtotal": subtotal,
			"taxable": subtotal,
			"gst_percent": gst_percent,
			"gst_amount": gst_amount,
			"total": flt(subtotal + gst_amount + included, 2),
			"kseb_label": _("KSEB Expenses"),
			"kseb_amount": 0.0 if included else kseb_amount,
			"kseb_included": included,
		}

	def kseb_in_price(self):
		"""Whether the package is set to include the KSEB expenses in the price (unticked
		Exclude KSEB expenses from the price). With no package they stay over and above."""
		return bool(self.solar_package) and frappe.db.get_value(
			"Solar Package", self.solar_package, "exclude_kseb_price") == 0

	def linked_charge(self, doctype):
		"""The total of the records of `doctype` raised against this estimate."""
		if self.is_new():
			return 0.0
		amounts = frappe.get_all(doctype, filters={"solar_design_estimate": self.name}, pluck="total_amount")
		return flt(sum(flt(a) for a in amounts), 2)

	def compute_options(self):
		"""Roll each option's total and fetch its warranty from the make. Never typed."""
		recommended = [row for row in self.options if row.is_recommended]
		if len(recommended) > 1:
			frappe.throw(
				_("Exactly one option may be flagged recommended; {0} are.").format(len(recommended)),
				title=_("Multiple Recommended Options"),
			)
		if self.options and not recommended:
			self.options[0].is_recommended = 1
			recommended = [self.options[0]]

		for row in self.options:
			# Rows priced on a whole package carry no make to read a type from; like the
			# seeded option they are the package's inverter alternatives.
			if not row.component_type and not row.component_make:
				row.component_type = "Inverter"
		self.resolve_option_components()
		self.number_options()
		for row in self.options:
			row.total_option_cost = flt(row.system_cost) + flt(row.additional_structure_cost) + self.extra_amount_value()
			if row.inverter_make:
				row.inverter_warranty_years = self.inverter_warranty_years(row.inverter_make, row.solar_package)

		self.recommended_option = recommended[0].option_name if recommended else None

	def recommended_row(self):
		for row in self.options:
			if row.is_recommended:
				return row
		return self.options[0] if self.options else None

	def resolve_option_components(self):
		"""Fill each option from the component and make chosen on it.

		A row states a component type and a make; everything priced follows from that.
		The package is the one this estimate is built on, narrowed to a package that
		actually carries that make where more than one is on file, and the cost is the
		package's price for that make. None of it is typed, so a price cannot drift from
		the package it is supposed to have come from.
		"""
		for row in self.options:
			if not row.component_make:
				continue
			make = frappe.db.get_value(
				"Component Make", row.component_make,
				["make_name", "component_type", "technology", "product_warranty_years"], as_dict=True,
			)
			if not make:
				continue
			if not row.component_type:
				row.component_type = make.component_type
			# The make links to a technology record; the option keeps its readable name.
			make.technology = technology_name(make.technology)
			row.technology = make.technology

			package = package_for_component(
				row.component_make, make.component_type, self.solar_package,
				self.capacity_for_package(), self.connection_type, self.company,
			)
			if package:
				row.solar_package = package
			cost = package_price_for_make(row.solar_package, make.component_type, make.make_name)
			if cost is not None:
				row.system_cost = cost
			if not row.option_name:
				row.option_name = make.technology or make.make_name

			# The hidden module and inverter fields stay filled: the proposal, the
			# quotation builder and the print format all read them, and they are what a
			# customer-facing document says about the kit. They are no longer typed here.
			if make.component_type == "Inverter":
				row.inverter_make = row.component_make
				row.inverter_specification = make.technology
				row.inverter_count = cint(row.units) or 1
				row.inverter_warranty_years = self.inverter_warranty_years(row.component_make, row.solar_package)
			elif make.component_type == "Module":
				row.module_make = row.component_make
				row.module_specification = make.technology
				row.module_count = cint(row.units) or 0

	def capacity_for_package(self):
		return flt(self.final_capacity_kw) or flt(self.override_capacity_kw) or flt(self.recommended_capacity_kw)

	def number_options(self):
		"""Number the options 1, 2, 3 within each component type, in row order.

		The numbering is per type because that is how the quote reads: three inverter
		options are Option 1, 2 and 3, and the modules start again at 1.
		"""
		counters = {}
		for row in self.options:
			key = row.component_type or ""
			counters[key] = counters.get(key, 0) + 1
			row.option_number = counters[key]

	def build_quoted_options(self):
		"""The customer-facing table: every row of the System & Options tab, one line each.

		A presentation of those tables and never a second place to type, so it is cleared
		and written fresh rather than merged - there is nothing here to preserve. Each
		component keeps one serial number across its lines.
		"""
		make = lambda name: frappe.db.get_value("Component Make", name, "make_name") if name else ""
		join = lambda *parts: " ".join(str(part) for part in parts if part)

		lines = []
		for row in self.get("panels"):
			lines.append((_("Solar Panel"), _("Solar PV Module"),
				join(row.panel_type, row.panel_capacity_wp and f"{flt(row.panel_capacity_wp):g} Wp", technology_name(row.panel_variant)),
				make(row.panel_make), row.nos, 0))
		for row in self.get("inverters"):
			lines.append((_("Inverter"), technology_name(row.inverter_type) or _("Inverter"),
				join(row.inverter_capacity_kw and f"{flt(row.inverter_capacity_kw):g} kW", row.inverter_phase),
				make(row.inverter_make), row.nos, 0))
		for row in self.get("batteries"):
			lines.append((_("Battery"), technology_name(row.battery_variant) or _("Battery"),
				join(row.battery_voltage and f"{flt(row.battery_voltage):g} V",
					row.battery_capacity_ah and f"{flt(row.battery_capacity_ah):g} Ah", row.battery_phase),
				make(row.battery_make), row.nos, 0))
		for row in self.get("bos_items"):
			lines.append((_("Balance of System"), row.item, row.specification, make(row.make), row.numbers, 0))
		for row in self.get("kseb_expenses"):
			lines.append((_("KSEB Expenses"), row.particulars, "", "", 0, row.amount))
		for row in self.get("mounting_expenses"):
			lines.append((_("Mounting Structure"), row.item, row.specification, make(row.make), row.capacity_kw, row.amount))
		for row in self.get("installation_expenses"):
			lines.append((_("Installation"), row.item, row.specification, "", 0, row.amount))

		self.set("quoted_options", [])
		serials = {}
		for component, item, specification, make_name, units, amount in lines:
			serials.setdefault(component, len(serials) + 1)
			self.append("quoted_options", {
				"sl_no": serials[component],
				"component_type": component,
				"option_label": item,
				"option_description": specification or "",
				"make": make_name or "",
				"units": flt(units),
				"system_cost": flt(amount),
			})

	def seed_option_from_package(self):
		"""The inverter alternatives of every package the estimate offers are its priced options.

		Each Package & Sizing row names a package (3 kWp, 5 kWp, ...), and each of those
		packages offers its inverters for that row's connection type: together they are the
		options a customer is shown, priced as the packages price them - the same options
		and prices the quotation offers. One is recommended, and it is always one of the
		recommended sizing row's package, since that is the system the rest of the estimate
		is designed and priced for.

		Those options are marked `from_package` and rebuilt from the packages on every save,
		so they follow a change of package or of its prices. An option added any other way
		- the desk's Add Option dialog, a make priced by hand - is not marked, and is never
		rewritten or removed here; an alternative such an option already offers is not
		added again beside it. With no package anywhere the table is left as it is.
		"""
		# Each option row is an estimate of its own (saved from its tab), so the priced options
		# are the recommended row's package only, the inverter that row chooses recommended.
		if not self.solar_package:
			return
		packages = [(self.solar_package, self.connection_type)]
		header = self.solar_package
		sizing_row = self.recommended_sizing_row()
		chosen_make = sizing_row.inverter_make if sizing_row and sizing_row.solar_package == header else None

		kept = [row for row in self.options if not row.from_package]
		flagged = self.flags.get("recommend_inverter_make") or chosen_make
		if flagged:
			for row in kept:
				row.is_recommended = 0
		kept_recommended = any(row.is_recommended for row in kept)
		before = next(((r.solar_package, r.inverter_make) for r in self.options if r.from_package and r.is_recommended), None)
		chosen = (header, flagged) if flagged else (before if before and before[0] == header else None)

		# Offered: each package's default inverter, and any other ticked on the design step;
		# less any unticked there. Every offered option goes into the system (its package's
		# panels once, its inverters), so the extra alternatives start unticked.
		excluded = self.excluded_options()
		included = self.included_options()
		if chosen_make:
			included.add((header, chosen_make))
		alternatives = []
		for package_name, phase in packages:
			package = frappe.get_cached_doc("Solar Package", package_name)
			by_hand = {r.inverter_make for r in kept if r.inverter_make and r.solar_package == package_name}
			candidates = package_inverter_alternatives(package, phase)
			default_make = next((r.inverter_make for r in candidates if r.is_default), None) or (
				candidates[0].inverter_make if candidates else None)
			for row in candidates:
				if row.inverter_make in by_hand:
					continue
				if (package_name, row.inverter_make) in excluded or (None, row.inverter_make) in excluded:
					continue
				if row.inverter_make != default_make and (package_name, row.inverter_make) not in included:
					continue
				alternatives.append((package, row))
		if not chosen or not any((p.name, r.inverter_make) == chosen for p, r in alternatives):
			own = [(p, r) for p, r in alternatives if p.name == header]
			pick = next(((p, r) for p, r in own if r.is_default), None) or (own[0] if own else None)
			chosen = (pick[0].name, pick[1].inverter_make) if pick else None

		makes = {
			m.name: m.make_name
			for m in frappe.get_all("Component Make", filters={"name": ["in", [r.inverter_make for _p, r in alternatives if r.inverter_make]]},
				fields=["name", "make_name"])
		}
		self.set("options", [])
		for n, (package, row) in enumerate(alternatives, start=1):
			module = default_module(package)
			price = default_price(package) or frappe._dict()
			self.append("options", {
				"option_name": _("Option {0} - {1} kW {2}").format(
					n, "{0:g}".format(flt(package.capacity_kw)), makes.get(row.inverter_make) or row.get("inverter_topology") or package.inverter_topology or ""
				).strip(),
				"component_type": "Inverter",
				"inverter_topology": row.get("inverter_topology") or package.inverter_topology or "String",
				"solar_package": package.name,
				"is_recommended": 1 if chosen == (package.name, row.inverter_make) and not kept_recommended else 0,
				# The inverter row's cost is the package price built with that inverter; the
				# default row's may be left blank, the Package Cost then holds it.
				"system_cost": flt(row.cost) or (flt(price.get("system_cost")) if row.is_default else 0.0),
				"additional_structure_cost": flt(price.get("additional_structure_and_cable_cost")),
				"module_make": module.module_make if module else None,
				"module_specification": module.module_specification if module else None,
				"module_count": module.module_count if module else None,
				"inverter_make": row.inverter_make,
				"inverter_specification": row.inverter_specification,
				"inverter_count": row.inverter_count,
				"display_order": n,
				"from_package": 1,
			})
		for row in kept:
			self.append("options", row)
		if self.options and not any(row.is_recommended for row in self.options):
			self.options[0].is_recommended = 1

	def included_options(self):
		"""Inverter alternatives ticked beyond each package's default, as (package, make)."""
		out = set()
		for line in (self.included_inverter_options or "").splitlines():
			package, _sep, make = line.strip().rpartition("|")
			if make:
				out.add((package or None, make))
		return out

	def sync_kit_from_options(self):
		"""Build the Solar Panel and Inverter tables from the offered inverter options.

		Each offered option puts its inverters in the system, and its package its panels -
		once per package, however many of its inverters are offered - so a 3 kW and a 5 kW
		option together are one system of both kits. Rows built this way carry an
		`option_key` and are rebuilt on every save, keeping a rate typed on them; a row
		without one was added by hand and is kept as it is. Returns False when there are no
		options to build from, so the package's own kit is used instead.
		"""
		ticked = [row for row in self.options if row.from_package and row.solar_package and row.inverter_make]
		if not ticked:
			return False

		def make_of(name):
			return frappe.db.get_value("Component Make", name, ["technology", "is_dcr"], as_dict=True) if name else None

		panels, inverters = {}, {}
		for option in ticked:
			package = frappe.get_cached_doc("Solar Package", option.solar_package)
			if package.name not in panels:
				# Its default panel, priced, keyed by the package; its other panels as Options.
				for values, suffix in package_panel_rows(package):
					panels[package.name + suffix] = {**values, "option_key": package.name + suffix}
			source = next((r for r in inverters_for_phase(package, self.connection_type) if r.inverter_make == option.inverter_make), None)
			inverter_make = make_of(option.inverter_make)
			key = f"{package.name}|{option.inverter_make}"
			if source and inverter_make and inverter_make.technology and flt(source.inverter_capacity_kw):
				inverters[key] = {
					"inverter_type": inverter_make.technology,
					"inverter_capacity_kw": source.inverter_capacity_kw,
					"inverter_count": cint(source.inverter_count) or None,
					"inverter_phase": inverter_phase(package, source) or None,
					"inverter_make": option.inverter_make,
					"specification": source.inverter_specification or None,
					**model_values(source),
					"option_key": key,
					"in_package": 1,
				}
		# Each package's other inverters for this connection - Solinteg beside Hoymiles, say -
		# shown as Options: an alternative, not priced. One unticked on the design step stays out.
		excluded = self.excluded_options()
		for package_name in dict.fromkeys(option.solar_package for option in ticked):
			package = frappe.get_cached_doc("Solar Package", package_name)
			for source in package_inverter_alternatives(package, self.connection_type):
				key = f"{package.name}|{source.inverter_make}"
				if key in inverters or {(package.name, source.inverter_make), (None, source.inverter_make)} & excluded:
					continue
				inverter_make = make_of(source.inverter_make)
				if inverter_make and inverter_make.technology and flt(source.inverter_capacity_kw):
					inverters[key] = {
						"inverter_type": inverter_make.technology,
						"inverter_capacity_kw": source.inverter_capacity_kw,
						"inverter_count": cint(source.inverter_count) or None,
						"inverter_phase": inverter_phase(package, source) or None,
						"inverter_make": source.inverter_make,
						"specification": source.inverter_specification or None,
						**model_values(source),
						"is_option": 1,
						"option_key": key,
						"in_package": 1,
					}

		# A count changed on the row - 7 panels where the package has 6 - is kept, as a
		# specification typed there is: the package only sets the count a row starts with.
		count_field = {"panels": "panel_count", "inverters": "inverter_count"}

		def rebuild(table, desired, same):
			rows = self.get(table)
			if not any(r.option_key for r in rows):
				# Filled from the package before options were built: those rows are the kit.
				rows = [r for r in rows if not any(same(r, values) for values in desired.values())]
			kept = {r.option_key: r for r in rows if r.option_key}
			by_hand = [r for r in rows if not r.option_key]
			self.set(table, [])
			for key, values in desired.items():
				old = kept.get(key)
				# The row keeps its name, so a change made to it can be told from the rest.
				self.append(table, {**values, **({"name": old.name} if old else {}),
					"rate": (old.rate if old else 0) or 0,
					# A new row starts as the package offers it - an alternative panel as an Option.
					"is_option": old.is_option if old else values.get("is_option", 0),
					# A specification typed on the row stands over the package's.
					**({"specification": old.get("specification")} if old and old.get("specification") else {}),
					# So does a model chosen on it, with or without its optimizer.
					**({"inverter_model": old.inverter_model, "with_optimizer": old.with_optimizer}
						if old and old.get("inverter_model") else {}),
					**({count_field[table]: cint(old.get(count_field[table]))} if old and cint(old.get(count_field[table])) else {})})
			for row in by_hand:
				self.append(table, row)

		rebuild("panels", panels, lambda r, v: r.panel_make == v["panel_make"] and flt(r.panel_capacity_wp) == flt(v["panel_capacity_wp"]))
		rebuild("inverters", inverters, lambda r, v: r.inverter_make == v["inverter_make"] and flt(r.inverter_capacity_kw) == flt(v["inverter_capacity_kw"]))
		# An Off-Grid or Hybrid system takes its packages' batteries while it has none of its own.
		if self.system_type in ("Off-Grid", "Hybrid") and not self.get("batteries"):
			for package_name in dict.fromkeys(option.solar_package for option in ticked):
				for row in frappe.get_cached_doc("Solar Package", package_name).get("batteries") or []:
					values = row.as_dict()
					for key in ("name", "parent", "parentfield", "parenttype", "idx", "doctype", "owner", "creation", "modified", "modified_by", "docstatus"):
						values.pop(key, None)
					self.append("batteries", {**values, "in_package": 1})
		# The kit is the options' now; choosing the package again must not refill it.
		self.equipment_package = self.solar_package
		return True

	def excluded_options(self):
		"""The package inverter alternatives not offered, as (package, make) pairs.

		Stored one per line as "package|make"; a bare make, written before options spanned
		more than one package, stands for that make in any package, as (None, make).
		"""
		out = set()
		for line in (self.excluded_inverter_makes or "").splitlines():
			line = line.strip()
			if not line:
				continue
			package, _sep, make = line.rpartition("|")
			out.add((package or None, make))
		return out

	# ---------------------------------------------------- generation & savings
	def compute_generation_and_savings(self):
		generation = calculations.estimate_generation(
			self.final_capacity_kw, self.specific_yield, self.average_shading_percent
		)
		self.estimated_annual_generation_kwh = generation["annual_generation_kwh"]
		self.estimated_monthly_generation_kwh = generation["monthly_generation_kwh"]

		band = calculations.estimate_daily_generation_band(
			self.final_capacity_kw, self.subject.discom_section
		)
		self.expected_daily_units_low = band["low_units_per_day"]
		self.expected_daily_units_high = band["high_units_per_day"]

		cycles = 12 if self.subject.billing_frequency == "Monthly" else 6
		self.units_offset_per_cycle = flt(self.estimated_annual_generation_kwh / cycles, 2) if cycles else 0.0

		tariff = self.electricity_tariff
		if tariff and self.annual_consumption_units:
			units_before = self.annual_consumption_units / cycles
			units_after = max(units_before - self.units_offset_per_cycle, 0)
			savings = calculations.calculate_savings(tariff, units_before, units_after)
			self.estimated_annual_savings = flt(savings["saving_amount"] * cycles, 2)
			self.savings_breakdown = json.dumps(savings, indent=1, default=str)
		else:
			self.estimated_annual_savings = 0.0
			self.savings_breakdown = None

	# ---------------------------------------------------------------- statutory
	def compute_statutory(self):
		"""Resolved from the fee schedule. A typed fee is never accepted.

		Registration is charged on the inverter capacity once inverters are designed in,
		and on the proposed system size until then.
		"""
		fees = statutory.get_statutory_fees(
			self.subject.discom,
			self.connection_type or self.subject.connection_type or "Single Phase",
			self.inverter_capacity_kw() or self.final_capacity_kw,
			self.net_meter_mode or "Purchased by Customer",
			self.estimate_date,
			self.company,
		)
		self.kseb_application_fee = fees["application_fee_gross"]
		self.kseb_registration_fee = fees["registration_fee_gross"]
		self.kseb_registration_refundable = fees["registration_refundable"]
		self.net_meter_charge = fees["net_meter_charge"]
		self.net_meter_monthly_rental = fees["net_meter_monthly_rental"]
		self.net_meter_allocation_lead_days = fees["net_meter_allocation_lead_days"]
		self.statutory_total = fees["statutory_total"]
		self.statutory_breakdown = json.dumps(fees, indent=1, default=str)

	def compute_expenses(self):
		"""KSEB fees as the schedule resolved them; mounting and installation by roof type."""
		fill_expense_tables(
			self,
			roof_type=self.roof_type,
			panel_kw=self.panel_capacity_kwp() or flt(self.final_capacity_kw),
			fees={
				"application_fee": self.kseb_application_fee,
				"registration_fee": self.kseb_registration_fee,
				"net_meter_charge": self.net_meter_charge,
			},
		)
		self.copy_package_kseb_rows()
		# The package includes flat-roof mounting and installation: the worked-out rows are
		# shown as included. Structure work beyond it is an Additional Structure; rows added
		# here by hand are priced as typed.
		for row in self.get("mounting_expenses"):
			row.in_package = 1 if self.solar_package and row.get("source") else 0
		for row in self.get("installation_expenses"):
			row.in_package = 1 if self.solar_package else 0
		for row in list(self.get("mounting_expenses")) + list(self.get("installation_expenses")):
			if self.included(row):
				row.amount = 0

	def copy_package_kseb_rows(self):
		"""The KSEB rows added by hand on the package, as rows of this estimate (source
		"package:<row>"), following the package on every save: changed there, changed here;
		removed there, or another package chosen, removed here. The schedule's fees are worked
		out by the estimate itself, so only the package's own extra rows are copied."""
		package_rows = []
		if self.solar_package and frappe.db.exists("Solar Package", self.solar_package):
			package_rows = [r for r in frappe.get_doc("Solar Package", self.solar_package).get("kseb_expenses") or []
				if not r.source and r.particulars]
		wanted = {"package:" + r.name: r for r in package_rows}
		rows = self.get("kseb_expenses")
		self.set("kseb_expenses", [r for r in rows if not (r.source or "").startswith("package:") or r.source in wanted])
		existing = {r.source: r for r in self.get("kseb_expenses") if r.source}
		for source, r in wanted.items():
			values = {"particulars": r.particulars, "rate": flt(r.rate), "qty": flt(r.qty) or 1, "amount": flt(r.amount)}
			if source in existing:
				existing[source].update(values)
			else:
				self.append("kseb_expenses", {"source": source, **values})
		for idx, row in enumerate(self.get("kseb_expenses"), 1):
			row.idx = idx

	# --------------------------------------------------------------- regulation
	def check_regulation(self):
		"""Recomputed on every validate, so a lapsed stay changes the estimate without a deploy."""
		result = regulation.check_connection_type(
			self.final_capacity_kw,
			self.connection_type or self.subject.connection_type,
			self.subject.discom,
			self.estimate_date,
			self.company,
		)
		self.connection_type_compliant = 1 if result["compliant"] else 0
		self.required_connection_type = result["required_type"]
		self.regulation_message = result["message"]

		if not result["compliant"]:
			clause = frappe.db.get_value("Grid Regulation Rule", result["rule"], "customer_facing_clause")
			message = frappe.utils.strip_html(clause or "") or result["message"]
			if self.docstatus == 1 or self.flags.submitting:
				frappe.throw(message, title=_("Grid Regulation"))
			frappe.msgprint(message, title=_("Grid Regulation"), indicator="red")
		elif result.get("stayed") and result.get("message") and not self.flags.in_test:
			frappe.msgprint(result["message"], title=_("Grid Regulation Stayed"), indicator="orange")

	def before_submit(self):
		self.flags.submitting = True
		self.check_regulation()

	# -------------------------------------------------------------- extra amount
	def extra_amount_value(self):
		"""The Extra Amount (internal): added into the system's price for this customer - the
		package line of the commercials, the total, each option's total - and never shown as
		a line of its own. Set from the portal (api/portal_estimate.set_extra_amount)."""
		return max(flt(self.get("extra_amount")), 0.0)

	def validate_extra_amount(self):
		"""Not below zero, with its reason; set only by those who may (may_set_extra_amount).
		Someone else saving keeps what is there - a new option keeps its estimate's."""
		from a3_sola.api.portal_estimate import may_set_extra_amount

		if flt(self.get("extra_amount")) < 0:
			frappe.throw(_("The Extra Amount cannot be below zero."), title=_("Extra Amount"))
		# What is held: the saved estimate's - a new option's, the estimate it is an option of.
		fields = ["extra_amount", "extra_amount_reason", "extra_amount_by", "extra_amount_on"]
		source = self.get("parent_estimate") if self.is_new() else self.name
		held = frappe.db.get_value(self.doctype, source, fields, as_dict=True) \
			if source and frappe.db.exists(self.doctype, source) else None
		changed = flt(self.get("extra_amount")) != flt(held.get("extra_amount") if held else 0) \
			or (self.get("extra_amount_reason") or "") != ((held.get("extra_amount_reason") if held else "") or "")
		if changed and not may_set_extra_amount():
			for field in ("extra_amount", "extra_amount_reason", "extra_amount_by", "extra_amount_on"):
				self.set(field, held.get(field) if held else None)
			return
		if flt(self.get("extra_amount")) and not (self.get("extra_amount_reason") or "").strip():
			frappe.throw(_("Give the reason for the Extra Amount."), title=_("Extra Amount"))
		if changed:
			self.extra_amount_by = frappe.session.user if flt(self.get("extra_amount")) else None
			self.extra_amount_on = frappe.utils.now_datetime() if flt(self.get("extra_amount")) else None
		if not flt(self.get("extra_amount")):
			self.extra_amount_reason = None

	# -------------------------------------------------------------- commercials
	def compute_commercials(self):
		row = self.recommended_row()
		if row:
			self.gross_system_cost = flt(row.system_cost)
			if not self.solar_package and row.solar_package:
				self.solar_package = row.solar_package
		# Built on a package with a price, that price is the system's cost.
		price = self.package_price() if self.solar_package else 0.0
		if price:
			self.gross_system_cost = price
		if self.survey and not flt(self.additional_civil_cost):
			self.additional_civil_cost = flt(self.survey.additional_civil_cost)

		option_extra = flt(row.additional_structure_cost) if row else 0.0
		self.total_project_cost = flt(self.gross_system_cost) + flt(self.additional_civil_cost) + option_extra \
			+ self.extra_amount_value()

		subsidy = calculations.get_subsidy_amount(
			self.subsidy_scheme, self.final_capacity_kw, self.consumer_category
		) if self.subsidy_scheme else {"subsidy_amount": 0.0, "slab_used": None, "message": ""}
		self.applicable_subsidy_amount = flt(subsidy["subsidy_amount"])
		self.subsidy_slab_used = subsidy["slab_used"]

		self.net_cost_to_customer = flt(self.total_project_cost) - flt(self.applicable_subsidy_amount)
		self.cost_per_kw = (
			flt(self.total_project_cost / self.final_capacity_kw, 2) if self.final_capacity_kw else 0.0
		)

		cashflow = calculations.build_cashflow(
			self.total_project_cost,
			self.applicable_subsidy_amount,
			self.estimated_annual_generation_kwh,
			self.estimated_annual_savings,
		)
		self.simple_payback_years = cashflow["simple_payback_years"]
		self.lifetime_savings = cashflow["lifetime_savings"]
		self.set("cashflow", [])
		for entry in cashflow["rows"]:
			self.append("cashflow", entry)

	def validate_subsidy_conditions(self):
		"""A subsidised job must be on the subsidy tariff (LT-I), DCR, within the size cap and not off-grid.

		None of this applies without subsidy: a non-DCR package or a larger system is
		legitimate for a commercial or unsubsidised job — the client's own 10 kWp proposal
		quotes non-DCR modules. The tariff category and size cap live in A3 Sola Settings.
		Without subsidy only the reverse applies: the package must not be a DCR one.
		"""
		if self.subsidy_option != "With Subsidy":
			# The other way round holds too: a DCR package is a subsidy package, priced off the
			# subsidy price list, so an unsubsidised job is quoted on a non-DCR one.
			if self.solar_package and frappe.db.get_value("Solar Package", self.solar_package, "is_dcr_compliant"):
				frappe.throw(
					_("Package {0} is a subsidy (DCR) package. Without subsidy, choose a non-DCR package, "
					  "or set Subsidy to With Subsidy.").format(frappe.bold(self.solar_package)),
					title=_("Subsidy Package Without Subsidy"),
				)
			return

		problems = []
		required_tariff = get_value("subsidy_tariff_category", "LT-I")
		# Compared as KSEB codes, so "LT-1A" on an old form and LT-I on file agree.
		tariff = self.tariff_code or self.tariff_category
		if tariff:
			have = kseb_code(tariff) or _normalise_tariff(tariff)
			need = kseb_code(required_tariff) or _normalise_tariff(required_tariff)
			if have != need:
				problems.append(
					_("Subsidy is only for {0} customers; this customer's tariff is {1}.").format(
						frappe.bold(required_tariff), frappe.bold(tariff)
					)
				)
		elif self.solar_consumer and not self.flags.in_test:
			# Not yet recorded is not the same as wrong; say so without blocking the save.
			frappe.msgprint(
				_("Customer {0} has no tariff category recorded; subsidy needs {1}.").format(
					frappe.bold(self.solar_consumer), frappe.bold(required_tariff)
				),
				title=_("Subsidy Conditions"),
				indicator="orange",
			)

		row = self.recommended_row()
		package = (row.solar_package if row else None) or self.solar_package
		if package and not frappe.db.get_value("Solar Package", package, "is_dcr_compliant"):
			problems.append(
				_("Package {0} is not DCR compliant; subsidy needs DCR panels.").format(frappe.bold(package))
			)

		for row in self.get("panels"):
			if row.panel_type == "Non-DCR":
				problems.append(
					_("Solar panel row {0} is Non-DCR; subsidy needs DCR panels.").format(row.idx)
				)

		max_kw = get_float("subsidy_max_capacity_kw", 10.0)
		if flt(self.final_capacity_kw) > max_kw:
			problems.append(
				_("Proposed system size is {0} kW; subsidy allows at most {1} kW.").format(
					frappe.bold(flt(self.final_capacity_kw, 3)), frappe.bold(max_kw)
				)
			)

		if self.system_type == "Off-Grid":
			problems.append(_("An Off-Grid system is not eligible for subsidy."))

		if problems:
			frappe.throw(
				"<br>".join(problems)
				+ "<br><br>"
				+ _("Fix these, or set Subsidy to Without Subsidy."),
				title=_("Subsidy Conditions Not Met"),
			)

	def on_update(self):
		self.size_to_customer()
		# The proposals quoting it get their PDF made again, while it has not gone out.
		from a3_sola.solar_crm.doctype.solar_proposal.solar_proposal import queue_for_estimate

		queue_for_estimate(self.name)

	def size_to_customer(self):
		"""The customer's (and its lead's) Proposed System Size is what the design proposal
		ends up at: its recommended option's. Only the proposal's own estimate says so, not an
		alternative option saved as an estimate of its own (parent_estimate)."""
		size = flt(self.final_capacity_kw, 3)
		if self.get("parent_estimate") or not size:
			return
		lead = self.lead
		if self.solar_consumer and frappe.db.exists("Solar Consumer", self.solar_consumer):
			if flt(frappe.db.get_value("Solar Consumer", self.solar_consumer, "approx_capacity_kw"), 3) != size:
				frappe.db.set_value("Solar Consumer", self.solar_consumer, "approx_capacity_kw", size)
			lead = lead or frappe.db.get_value("Solar Consumer", self.solar_consumer, "lead")
		if lead and frappe.db.exists("Lead", lead) and frappe.get_meta("Lead").get_field("approx_capacity_kw") \
				and flt(frappe.db.get_value("Lead", lead, "approx_capacity_kw"), 3) != size:
			frappe.db.set_value("Lead", lead, "approx_capacity_kw", size)

	def on_submit(self):
		# A lead-only estimate has no consumer status to advance yet; the consumer picks
		# the stage up when it is created from the lead.
		if self.solar_consumer:
			frappe.get_doc("Solar Consumer", self.solar_consumer).set_status("Designed")
		self.update_linked_opportunity()

	def update_linked_opportunity(self):
		if not self.solar_consumer:
			return
		opportunity = frappe.db.get_value(
			"Opportunity", {"solar_consumer": self.solar_consumer, "status": ["!=", "Lost"]}, "name"
		)
		if not opportunity:
			return
		frappe.db.set_value(
			"Opportunity",
			opportunity,
			{
				"solar_design_estimate": self.name,
				"capacity_kw": self.final_capacity_kw,
				"opportunity_amount": self.total_project_cost,
			},
			update_modified=False,
		)


# The equipment tables priced per unit, and the field holding each row's count.
EQUIPMENT_COUNT = {"panels": "nos", "inverters": "nos", "batteries": "nos", "bos_items": "numbers"}

# The commercials, one line per System & Options table, in the order the tab shows them.
COMMERCIAL_LINES = (
	("panels", "Solar Panel"),
	("inverters", "Inverter"),
	("batteries", "Battery"),
	("bos_items", "Balance of System"),
	("kseb_expenses", "KSEB Expenses"),
	("mounting_expenses", "Mounting Structure Expenses"),
	("installation_expenses", "Installation Expenses"),
)

# Charges kept in their own records, raised against the estimate, and priced after its own
# tables: (commercials key, doctype, sign). A discount takes away.
LINKED_CHARGES = (
	("additional_structure", "Additional Structure", 1),
	("additional_cable", "Additional Cable", 1),
	("special_discount", "Special Discount", -1),
)


# Inverter technology names as the package's topology choices.
TOPOLOGY_BY_TECHNOLOGY = {
	"String On-Grid": "String",
	"String with Optimiser": "String with Optimiser",
	"Microinverter": "Microinverter",
}


@frappe.whitelist()
def package_values_from_estimate(doc):
	"""A new Solar Package's values, drawn from an estimate's System & Options tab.

	Takes the form's document as it stands, saved or not, and saves nothing: the desk opens
	the result as an unsaved package for the user to review. The expense tables travel as
	they are; the package refreshes their computed rows on its own save.
	"""
	frappe.has_permission("Solar Package", "create", throw=True)
	estimate = frappe.get_doc(frappe.parse_json(doc))
	make = lambda name: frappe.db.get_value("Component Make", name, "make_name") if name else ""
	join = lambda *parts: " ".join(str(part) for part in parts if part)

	kw = flt(estimate.override_capacity_kw) or flt(estimate.final_capacity_kw) or estimate.panel_capacity_kwp()
	connection = estimate.connection_type or "Single Phase"
	system_type = estimate.system_type or "On-Grid"
	first_inverter = next((row for row in estimate.get("inverters") if row.inverter_type), None)
	topology = (
		"Hybrid" if system_type == "Hybrid"
		else TOPOLOGY_BY_TECHNOLOGY.get(technology_name(first_inverter.inverter_type)) if first_inverter
		else None
	) or "String"
	panels = estimate.get("panels")

	values = {
		"package_name": _("{0} kWp {1} {2}").format(f"{kw:g}", connection, system_type),
		"specification_code": join(f"{kw:g}KW", "3PH" if connection == "Three Phase" else "1PH",
			topology if topology != "String" else ""),
		"capacity_kw": kw,
		"system_type": system_type,
		"connection_type": connection,
		"inverter_topology": topology,
		"is_dcr_compliant": 1 if panels and all(row.panel_type == "DCR" for row in panels) else 0,
		"company": estimate.company,
		"roof_type": estimate.roof_type,
		"modules": [
			{
				"module_specification": join(row.panel_type, row.panel_capacity_wp and f"{flt(row.panel_capacity_wp):g} Wp",
					technology_name(row.panel_variant)) or _("Solar PV Module"),
				"module_make": row.panel_make,
				"module_wattage": row.panel_capacity_wp,
				"module_count": row.nos,
			}
			for row in panels
		],
		"inverters": [
			{
				"inverter_specification": join(technology_name(row.inverter_type),
					row.inverter_capacity_kw and f"{flt(row.inverter_capacity_kw):g} kW", row.inverter_phase) or _("Inverter"),
				"inverter_make": row.inverter_make,
				"inverter_capacity_kw": row.inverter_capacity_kw,
				"inverter_count": row.nos,
			}
			for row in estimate.get("inverters")
		],
		"system_items": [
			{"system_type": row.item, "specification": row.specification, "make": row.make, "qty": row.numbers}
			for row in estimate.get("bos_items")
		],
	}
	for table in ("batteries", "kseb_expenses", "mounting_expenses", "installation_expenses"):
		values[table] = [
			{df.fieldname: row.get(df.fieldname) for df in row.meta.fields if df.fieldtype not in ("Section Break", "Column Break")}
			for row in estimate.get(table)
		]
	return values


@frappe.whitelist()
def compare_packages(design_estimate):
	"""Run the calculation across every active package within +/- 2 kW of the recommendation."""
	doc = frappe.get_doc("Solar Design Estimate", design_estimate)
	doc.check_permission("read")
	target = flt(doc.final_capacity_kw)

	packages = frappe.get_all(
		"Solar Package",
		filters={
			"is_active": 1,
			"status": "Active",
			"company": doc.company,
			"capacity_kw": ["between", [target - 2, target + 2]],
		},
		fields=["name", "specification_code", "package_name", "capacity_kw", "is_dcr_compliant"],
		order_by="capacity_kw",
	)
	# The price is the default configuration's, fetched for the whole comparison at once.
	prices = default_prices([p.name for p in packages])

	rows = []
	for pkg in packages:
		subsidy = (
			calculations.get_subsidy_amount(doc.subsidy_scheme, pkg.capacity_kw, doc.consumer_category)
			if doc.subsidy_scheme
			else {"subsidy_amount": 0.0}
		)
		generation = calculations.estimate_generation(
			pkg.capacity_kw, doc.specific_yield, doc.average_shading_percent
		)
		cost = flt((prices.get(pkg.name) or {}).get("system_cost"))
		net = cost - flt(subsidy["subsidy_amount"])
		annual_savings = (
			flt(doc.estimated_annual_savings) * (flt(pkg.capacity_kw) / flt(doc.final_capacity_kw))
			if doc.final_capacity_kw
			else 0.0
		)
		cashflow = calculations.build_cashflow(cost, subsidy["subsidy_amount"], generation["annual_generation_kwh"], annual_savings)
		rows.append(
			{
				"package": pkg.name,
				"specification_code": pkg.specification_code,
				"capacity_kw": pkg.capacity_kw,
				"is_dcr_compliant": pkg.is_dcr_compliant,
				"cost": cost,
				"subsidy": flt(subsidy["subsidy_amount"]),
				"net_cost": net,
				"annual_generation_kwh": generation["annual_generation_kwh"],
				"annual_savings": flt(annual_savings, 2),
				"payback_years": cashflow["simple_payback_years"],
			}
		)
	return rows


def _is_module_group(group):
	"""Whether an item group is the Modules group or under it."""
	if not group or not frappe.db.exists("Item Group", "Modules"):
		return False
	if group == "Modules":
		return True
	lft, rgt = frappe.db.get_value("Item Group", "Modules", ["lft", "rgt"])
	own = frappe.db.get_value("Item Group", group, ["lft", "rgt"])
	return bool(own and lft < own[0] and own[1] < rgt)


def panel_item_values(item_name, is_dcr=None):
	"""What a module Item's name says of the panel: its Wp ("550 Wp ...") and DCR type (its
	name's "Non-DCR" or "DCR", else the Item's DCR flag)."""
	found = re.search(r"(\d+(?:\.\d+)?)\s*Wp", item_name or "", re.IGNORECASE)
	upper = (item_name or "").upper()
	panel_type = "Non-DCR" if "NON-DCR" in upper or "NON DCR" in upper else "DCR" if "DCR" in upper else \
		("DCR" if is_dcr else "Non-DCR") if is_dcr is not None else ""
	return {"wp": flt(found.group(1)) if found else 0, "type": panel_type}


def panel_item_type(item_code):
	"""A panel Item's own DCR type - "DCR" or "Non-DCR" - from its name, else its DCR tick; ""
	for no Item. A make can sell both kinds (Renewsys has DCR and Non-DCR panels), so the Item
	named on a row decides, not the make's DCR flag."""
	if not item_code:
		return ""
	values = frappe.db.get_value("Item", item_code, ["item_name", "is_dcr"], as_dict=True) \
		if frappe.get_meta("Item").has_field("is_dcr") else frappe._dict(item_name=frappe.db.get_value("Item", item_code, "item_name"))
	if not values:
		return ""
	return panel_item_values(values.item_name or item_code, values.get("is_dcr"))["type"]


def make_mismatch(make, technology):
	"""Why `make` does not belong under `technology`, or None when it does or either is unset."""
	if not (make and technology):
		return None
	make_name, make_technology = frappe.db.get_value("Component Make", make, ["make_name", "technology"])
	if make_technology == technology:
		return None
	return _("make {0} is not a {1} make.").format(frappe.bold(make_name), frappe.bold(technology_name(technology)))


def unit_count(required, unit_size):
	"""Whole units of `unit_size` to cover `required`, rounded up: 18.15 is 19."""
	if not (flt(required) and flt(unit_size)):
		return 0
	# Round first so 5500 W of 550 Wp panels is 10, not 11 from float noise.
	return math.ceil(round(flt(required) / flt(unit_size), 6))


def _normalise_tariff(value):
	"""LT-1A, lt 1a and LT1A are the same category as written on different forms."""
	return "".join(ch for ch in (value or "").upper() if ch.isalnum())


@frappe.whitelist()
def add_option_from_package(design_estimate, solar_package, inverter_option="1", option_name=None):
	"""Append a priced option from a package, using one of its inverter options.

	`inverter_option` is the position in the package's inverter table, counting from one -
	it was the 1 or 2 of the old fixed pair, and it now reaches a third option as well.
	Out of range falls back to the package's default rather than failing: the caller is a
	button, and an estimate with the wrong inverter is easier to fix than one that refused.

	This is how a three-option proposal like the client's 10 kWp document gets built in
	three clicks instead of three documents.
	"""
	doc = frappe.get_doc("Solar Design Estimate", design_estimate)
	doc.check_permission("write")
	pkg = frappe.get_cached_doc("Solar Package", solar_package)

	position = cint(inverter_option)
	rows = options(pkg, "inverters")
	chosen = rows[position - 1] if 0 < position <= len(rows) else default_inverter(pkg)
	module = default_module(pkg)
	# The price of the inverter option this option names, not of the package's default.
	price = price_for(pkg, chosen)
	topology = (chosen.get("inverter_topology") if chosen else None) or pkg.inverter_topology

	doc.append(
		"options",
		{
			"option_name": option_name or f"Option {len(doc.options) + 1} - {topology}",
			"inverter_topology": topology,
			"solar_package": pkg.name,
			"module_make": module.module_make if module else None,
			"module_specification": module.module_specification if module else None,
			"module_count": module.module_count if module else None,
			"inverter_make": chosen.inverter_make if chosen else None,
			"inverter_specification": chosen.inverter_specification if chosen else None,
			"inverter_count": chosen.inverter_count if chosen else None,
			"system_cost": flt(price.get("system_cost")),
			"additional_structure_cost": flt(price.get("additional_structure_and_cable_cost")),
			"display_order": len(doc.options) + 1,
			"is_recommended": 1 if not doc.options else 0,
		},
	)
	doc.save()
	return doc.name


def package_bom_rows(package, used):
	"""The package's BOM rows an estimate takes, per estimate table: those typed into its Material
	BOM, Structure BOMs and Expenses that apply where `used` are the estimate's Items."""
	from a3_sola.api.package_bom_tree import is_own

	# The rows typed into the package's tables - not those a save once copied in from its other
	# tabs, nor a bundle's or a BOM's items listed under it (package_bom_tree).
	return {
		field: [{f: row.get(f) for f in BOM_ROW_FIELDS} for row in package.get(source) or []
			if row.item and is_own(row) and package_bom_tables.applies(row, used)]
		for field, source, _label in ESTIMATE_BOMS
	}


def without_dcdb(rows, est):
	"""{table: rows} less the DCDB lines, where the design is priced with a micro inverter:
	each panel's inverter takes its DC on the roof, so there is no DC to combine."""
	from a3_sola.api.microinverter import is_dcdb, uses_microinverter

	if not uses_microinverter(est):
		return rows

	def dcdb(row):
		item = row.get("item")
		return is_dcdb(item) or is_dcdb(row.get("description")) or is_dcdb(item and frappe.db.get_value("Item", item, "item_name"))

	return {field: [r for r in table if not dcdb(r)] for field, table in rows.items()}


def bom_tables(estimate):
	"""An estimate's Material BOM, Structure BOM and Expenses as the proposal, quotation and
	sales order show them - read from the estimate, never kept on those records. An estimate
	saved before it had these tables, and not since, shows its package's rows as a save would
	copy them."""
	est = frappe.get_doc("Solar Design Estimate", estimate) if isinstance(estimate, str) else estimate
	own = est.get("bom_basis") or any(est.get(field) for field, _source, _label in ESTIMATE_BOMS)
	if own or not est.get("solar_package") or not frappe.db.exists("Solar Package", est.solar_package):
		rows = {field: est.get(field) or [] for field, _source, _label in ESTIMATE_BOMS}
	else:
		package = frappe.get_cached_doc("Solar Package", est.solar_package)
		rows = package_bom_rows(package, est.bom_used_items(package))
	# A micro-inverter design has no DCDB (api/microinverter), whatever its rows were copied with.
	rows = without_dcdb(rows, est)
	out = []
	for field, _source, label in ESTIMATE_BOMS:
		lines = []
		for row in rows[field]:
			if not row.get("item"):
				continue
			item = frappe.db.get_value("Item", row.get("item"), ["item_name", "item_group", "stock_uom"], as_dict=True) or {}
			qty, rate = flt(row.get("qty")), flt(row.get("rate"))
			lines.append({
				"item": row.get("item"), "item_name": item.get("item_name") or row.get("item"),
				"category": row.get("category") or item.get("item_group") or "", "uom": row.get("uom") or item.get("stock_uom") or "",
				"qty": qty, "rate": rate, "amount": flt(row.get("amount")) or flt(qty * rate, 2),
			})
		if field == "material_bom":
			lines += add_on_bom_lines(est)
		out.append({"key": field, "label": label, "rows": lines, "total": flt(sum(r["amount"] for r in lines), 2)})
	return out


#: The category an add-on's line is listed under in the Material BOM.
ADD_ON_CATEGORY = "Optional Add-on"


def add_on_bom_lines(est):
	"""The Optional Add-ons the customer takes (not an Option), as Material BOM lines: an add-on
	naming an Item is that Item, as many as it is for; one naming none but adding panels (Supply
	and Installation of 1 Solar Panel) is that many more of the design's priced panel. One that
	is neither - a warranty extension - has nothing to build, and no line."""
	priced_panel = next((r.get("panel_item") for r in est.get("panels") or [] if not r.get("is_option") and r.get("panel_item")), None)
	lines = []
	for row in est.get("optional_add_ons") or []:
		if row.get("is_option"):
			continue
		item, qty = row.get("item_code"), flt(row.get("nos")) or 1
		if not item and cint(row.get("panel_count")) and priced_panel:
			item, qty = priced_panel, cint(row.get("panel_count"))
		elif item and cint(row.get("panel_count")):
			qty = cint(row.get("panel_count"))
		if not item or not frappe.db.exists("Item", item):
			continue
		info = frappe.db.get_value("Item", item, ["item_name", "stock_uom"], as_dict=True)
		lines.append({
			"item": item, "item_name": info.item_name or item, "category": ADD_ON_CATEGORY, "uom": info.stock_uom or "Nos",
			"qty": qty, "rate": flt(flt(row.get("amount")) / qty, 2) if qty else 0, "amount": flt(row.get("amount")),
			"add_on": row.get("item") or "",
		})
	return lines


def package_panel_rows(package):
	"""A package's panels as estimate panel rows, each with the suffix that keys it: the
	default panel first, priced, then every other panel the package offers - another make of
	the same DCR type - as an Option, shown beside it and not priced. Ticking one of those
	makes it the priced panel, as for any Option."""
	default = default_module(package)
	modules = ([default] if default else []) + [m for m in options(package, "modules") if m is not default]
	rows = []
	for module in modules:
		make = frappe.db.get_value("Component Make", module.module_make, ["technology", "is_dcr"], as_dict=True) \
			if module.module_make else None
		if not (make and make.technology and flt(module.module_wattage)):
			continue
		is_default = module is default
		rows.append(({
			# The package's own Item and text for it, as its Solar Panel row has them.
			"panel_item": module.module_item or None,
			"specification": module.module_specification or None,
			"alternate_makes": module.get("module_alternate_makes") or None,
			"panel_type": panel_item_type(module.module_item)
				or ("DCR" if make.is_dcr or package.is_dcr_compliant else "Non-DCR"),
			"panel_capacity_wp": module.module_wattage,
			"panel_count": cint(module.module_count) or None,
			"panel_variant": make.technology,
			"panel_make": module.module_make,
			"is_option": 0 if is_default else 1,
			"in_package": 1,
		}, "" if is_default else "|panel|{0}|{1:g}".format(module.module_make, flt(module.module_wattage))))
	return rows


def package_inverter_alternatives(package, phase=None):
	"""A package's inverter rows that are offered as options: the default, and any other
	with a specification or a price - the same rows the quotation lists - narrowed to the
	inverters for this connection type when one is given."""
	return [
		row for row in inverters_for_phase(package, phase)
		if row.is_default or row.inverter_specification or flt(row.cost)
	]


def package_for_component(component_make, component_type, current_package, capacity_kw, connection_type, company=None):
	"""The package to price this component against.

	The estimate's own package when it already carries this make, because that is the
	system being quoted. Otherwise a package of the same size and phase that does carry
	it - a microinverter option is a different package from a string one, and choosing
	the make is how a person picks between them. Only the estimate's own company's packages
	are candidates: another company's would be refused as a cross-company link.
	"""
	if current_package and _package_has_make(current_package, component_make):
		return current_package

	filters = {"is_active": 1, "status": "Active"}
	if capacity_kw:
		filters["capacity_kw"] = capacity_kw
	if connection_type:
		filters["connection_type"] = connection_type
	if company:
		filters["company"] = company
	candidates = frappe.get_all("Solar Package", filters=filters, pluck="name",
	                            order_by="modified desc", limit_page_length=0)
	for name in candidates:
		if _package_has_make(name, component_make):
			return name
	return current_package


def _package_has_make(package, component_make):
	return bool(frappe.db.exists(
		"Solar Package Component", {"parent": package, "make": component_make}
	))


def package_price_for_make(package, component_type, make_name):
	"""The package's price built with this make of inverter: the Cost of its inverter option of
	that make, or None when it has none - zero is a price, and a missing price is not. Any
	other component is priced with the package."""
	if not package or not make_name or component_type != "Inverter":
		return None
	for row in frappe.get_cached_doc("Solar Package", package).get("inverters") or []:
		if flt(row.cost) and make_name in (row.inverter_make, row.inverter_specification,
				frappe.db.get_value("Component Make", row.inverter_make, "make_name") if row.inverter_make else None):
			return flt(row.cost)
	return None


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def package_component_query(doctype, txt, searchfield, start, page_len, filters):
	"""The makes an option row may choose for one component: its package's own, the
	package's default first. `filters` names the solar_package, the component (panels,
	inverters or batteries) and the row's connection type."""
	filters = frappe._dict(frappe.parse_json(filters) or {})
	if not filters.solar_package or filters.component not in ("panels", "inverters", "batteries"):
		return []
	if not frappe.has_permission("Solar Package", "read", filters.solar_package):
		return []
	offered = package_components(filters.solar_package, filters.connection_type or None)[filters.component]
	txt = (txt or "").lower()
	rows = [(o["value"], o["label"] + (" (in package)" if o["default"] else "")) for o in offered
		if not txt or txt in o["label"].lower() or txt in o["value"].lower()]
	return rows[cint(start):cint(start) + cint(page_len or 20)]


def model_values(package_row):
	"""An estimate inverter row's model fields from the package row it is built on: the
	model chosen, and the model the package's price is built on."""
	model = package_row.get("inverter_model")
	optimizer = cint(package_row.get("with_optimizer"))
	return {"inverter_model": model, "with_optimizer": optimizer,
		"package_model": model, "package_with_optimizer": optimizer}


def model_difference(row):
	"""What an inverter row's model costs over the model its package is priced on: an SE5000H
	where the package is built on an SE3000H, or the optimizer taken off. 0 without both."""
	if not (row.get("inverter_model") and row.get("package_model")):
		return 0.0
	return flt(
		inverter_model.price(row.inverter_model, row.with_optimizer)
		- inverter_model.price(row.package_model, row.package_with_optimizer), 2)
