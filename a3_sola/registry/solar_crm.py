# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Registry for the Solar CRM module (Phase 1)."""

MODULE_NAME = "Solar CRM"

#: Every doctype this module owns.
DOCTYPES = [
	"A3 Sola Settings",
	"DISCOM",
	"DISCOM Section",
	"Roof Type",
	"Subsidy Scheme",
	"Subsidy Slab",
	"Electricity Tariff",
	"Tariff Slab",
	"KSEB Tariff Category",
	"Statutory Fee Schedule",
	"Net Meter Charge",
	"Grid Regulation Rule",
	"Component Make",
	"Scope Of Work Item",
	"Brand Link",
	"Outreach Cadence Step",
	"Outreach Message Template",
	"Solar Package",
	"Solar Package Component",
	"Solar Package Module",
	"Solar Package Inverter",
	"Solar Package System Item",
	"Solar Package Price",
	"Solar Package Material BOM",
	"Solar Package Expense",
	"Customer KYC Document",
	"Solar Consumer",
	"Site Survey",
	"Roof Segment",
	"Shadow Observation",
	"Survey Image",
	"EHS Checklist Item",
	"Solar Design Estimate",
	"Design Estimate Option",
	"Design Estimate Sizing Option",
	"Cashflow Projection",
	"Subsidy Eligibility Check",
	"Eligibility Rule Result",
	"Solar Proposal",
	"Solar Proposal Version",
	"Solar Proposal Estimate",
	"Outreach Log",
	"Additional Structure",
	"Additional Structure Item",
	"Additional Cable",
	"Additional Cable Item",
	"Special Discount",
	"Special Discount Item",
	"Solar Event",
	"Solar Event Package",
]

#: Doctypes that carry a company field and therefore need tenant isolation hooks.
#: Child tables are excluded - they are reached through their parent, which is guarded.
#: A3 Sola Settings is excluded because a Single has no company. DISCOM and DISCOM Section,
#: and the masters a regulator or the government sets - Subsidy Scheme, Electricity Tariff,
#: Statutory Fee Schedule and Grid Regulation Rule - are excluded because they are shared:
#: every company works with the same board, offices, tariffs, fees, schemes and rules.
PERMISSION_DOCTYPES = [
	"Roof Type",
	"Component Make",
	"Outreach Message Template",
	"Solar Package",
	"Solar Consumer",
	"Site Survey",
	"Solar Design Estimate",
	"Subsidy Eligibility Check",
	"Solar Proposal",
	"Additional Structure",
	"Additional Cable",
	"Special Discount",
	"Solar Event",
]

DOC_EVENTS = {
	# Every doctype: a site default (tariff, fee schedule, subsidy scheme) that is another
	# company's record becomes the record's own company's one (api/company_defaults).
	"*": {
		"before_validate": ["a3_sola.api.company_defaults.localise_defaults"],
		# A record numbered by its naming series counts in its company's own series (api/naming).
		"autoname": ["a3_sola.api.naming.company_series"],
	},
	"Lead": {
		"before_insert": ["a3_sola.api.partner_scope.stamp_dealer"],
		"validate": ["a3_sola.overrides.lead.validate"],
		# A renamed lead renames its customer, and through it the ERPNext Customer.
		"on_update": ["a3_sola.overrides.lead.on_update"],
	},
	"Opportunity": {
		"validate": ["a3_sola.overrides.opportunity.validate"],
	},
	"Quotation": {
		"before_validate": ["a3_sola.api.dealers.stamp_partner","a3_sola.api.quotation_option.ensure_party", "a3_sola.api.quotation_option.apply_option",
			"a3_sola.overrides.quotation.loan_from_lead"],
		"validate": ["a3_sola.overrides.quotation.validate"],
		"on_submit": ["a3_sola.overrides.quotation.on_submit"],
	},
	# Made or edited, a proposal moves its lead's outreach on (Step 2, followed up the next day).
	"Solar Proposal": {
		"on_update": ["a3_sola.api.outreach.note_proposal"],
		"on_submit": ["a3_sola.api.outreach.note_proposal"],
		"on_update_after_submit": ["a3_sola.api.outreach.note_proposal"],
	},
	"Sales Order": {
		"before_validate": ["a3_sola.api.dealers.stamp_partner"],
		"validate": ["a3_sola.overrides.sales_order.validate_delivery_dates", "a3_sola.overrides.sales_order.no_gst_on_solar_orders",
			"a3_sola.api.dealers.snapshot_order"],
		"on_submit": ["a3_sola.overrides.sales_order.on_submit"],
		"before_update_after_submit": ["a3_sola.api.dealers.snapshot_order"],
	},
	# A KYC file added after the job opened still reaches the job's register.
	"Solar Consumer": {"before_insert": ["a3_sola.api.partner_scope.stamp_dealer"],
		"on_update": ["a3_sola.api.kyc.sync_register"]},
	"Company": {
		"validate": ["a3_sola.overrides.company.validate"],
	},
}

SCHEDULER_EVENTS = {
	"daily": [
		"a3_sola.api.outreach.daily_followup_scan",
	],
}

#: Module-filtered so `bench export-fixtures` does not drag unrelated records in.
FIXTURES = [
	{"dt": "Custom Field", "filters": [["module", "=", MODULE_NAME]]},
	{"dt": "Property Setter", "filters": [["module", "=", MODULE_NAME]]},
	{"dt": "Role", "filters": [["name", "like", "Solar %"]]},
	{"dt": "Workflow", "filters": [["name", "like", "Solar %"]]},
	{"dt": "Workflow State", "filters": [["name", "like", "Solar %"]]},
	{"dt": "Workflow Action Master", "filters": [["name", "like", "Solar %"]]},
	{"dt": "Notification", "filters": [["module", "=", MODULE_NAME]]},
]
