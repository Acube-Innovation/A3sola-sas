# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""Custom fields on standard ERPNext doctypes.

Delivered as fixtures from a3_sola. Nothing here modifies a file inside the erpnext app.
Every field carries module="Solar CRM" so `bench export-fixtures` stays module-scoped.
"""

MODULE = "Solar CRM"
CATEGORY = "Residential\nGroup Housing\nCommercial\nIndustrial\nGovernment"
CADENCE = (
	"Step 1: First Contact\nStep 2: 24hr Nudge\nStep 3: Value/ROI\n"
	"Step 4: Breakup/Close\nCompleted: Proposal Sent"
)
#: What an attached file is. The consumer's KYC types first, so a file of one of those on a
#: Solar Consumer is also its KYC row (api/portal_attachments), then the rest.
DOCUMENT_TYPES = (
	"\nKSEB Bill\nPAN\nAadhaar Front\nAadhaar Back\nBank Proof\nBank Passbook\nCancelled Cheque\n"
	"Income Tax Return\nLand Tax Receipt\nBuilding Tax Receipt\nPre-Installation Photo\nPhoto\nDigital Approval Letter\n"
	"PM Surya Ghar Acknowledgement\nOther"
)
#: What a visitor registering at an event says about the place and the system (Lead).
INTEREST = "Home\nShop or Office\nIndustry\nInstitution"
SYSTEM_TYPE = "On-grid\nOff-grid\nHybrid\nNot sure"
CALL_TIME = "Morning\nAfternoon\nEvening\nAny time"
LEAD_STATUS = (
	"New\nContacted\nIn Discussion\nSite Visit Scheduled\nConverted / Won\n"
	"Closed / Unresponsive\nNot Interested\nNo Feasibility"
)

CUSTOM_FIELDS = {
	# ------------------------------------------------------------------ Company
	"Company": [
		{
			"fieldname": "a3s_registered_vendor_sb",
			"fieldtype": "Section Break",
			"label": "Registered Portal Vendor",
			"insert_after": "date_of_incorporation",
			"collapsible": 1,
			"description": (
				"The entity registered as the vendor on the national portal and named on DISCOM "
				"and bank paperwork. Often not the same entity that issues the proposal."
			),
		},
		{"fieldname": "registered_vendor_name", "fieldtype": "Data", "label": "Registered Vendor Name", "insert_after": "a3s_registered_vendor_sb"},
		{"fieldname": "registered_vendor_address", "fieldtype": "Small Text", "label": "Registered Vendor Address", "insert_after": "registered_vendor_name"},
		{"fieldname": "mnre_vendor_registration_no", "fieldtype": "Data", "label": "MNRE Vendor Registration No", "insert_after": "registered_vendor_address"},
		{"fieldname": "a3s_registered_vendor_cb", "fieldtype": "Column Break", "insert_after": "mnre_vendor_registration_no"},
		{"fieldname": "national_portal_vendor_id", "fieldtype": "Data", "label": "National Portal Vendor ID", "insert_after": "a3s_registered_vendor_cb"},
		{"fieldname": "registered_vendor_contact", "fieldtype": "Data", "label": "Registered Vendor Contact", "insert_after": "national_portal_vendor_id"},
		{"fieldname": "registered_vendor_email", "fieldtype": "Data", "label": "Registered Vendor Email", "insert_after": "registered_vendor_contact"},

		{"fieldname": "a3s_epc_sb", "fieldtype": "Section Break", "label": "Executing EPC", "insert_after": "registered_vendor_email", "collapsible": 1},
		{"fieldname": "epc_name", "fieldtype": "Data", "label": "EPC Name", "insert_after": "a3s_epc_sb"},
		{"fieldname": "epc_address", "fieldtype": "Small Text", "label": "EPC Address", "insert_after": "epc_name"},
		{"fieldname": "epc_contact_no", "fieldtype": "Data", "label": "EPC Contact No", "insert_after": "epc_address"},
		{"fieldname": "epc_email", "fieldtype": "Data", "label": "EPC Email", "insert_after": "epc_contact_no"},
		{"fieldname": "a3s_epc_cb", "fieldtype": "Column Break", "insert_after": "epc_email"},
		{"fieldname": "epc_authorised_signatory", "fieldtype": "Data", "label": "Authorised Signatory", "insert_after": "a3s_epc_cb"},
		{"fieldname": "epc_signatory_designation", "fieldtype": "Data", "label": "Signatory Designation", "insert_after": "epc_authorised_signatory"},
		{"fieldname": "epc_signature_image", "fieldtype": "Attach Image", "label": "Signature Image", "insert_after": "epc_signatory_designation"},
		{"fieldname": "company_stamp_image", "fieldtype": "Attach Image", "label": "Company Stamp", "insert_after": "epc_signature_image"},

		{"fieldname": "a3s_payee_sb", "fieldtype": "Section Break", "label": "Payee Bank", "insert_after": "company_stamp_image", "collapsible": 1},
		{"fieldname": "payee_legal_name", "fieldtype": "Data", "label": "Payee Legal Name", "insert_after": "a3s_payee_sb"},
		{"fieldname": "payee_pan", "fieldtype": "Data", "label": "PAN", "insert_after": "payee_legal_name"},
		{"fieldname": "payee_gstin", "fieldtype": "Data", "label": "GSTIN", "insert_after": "payee_pan"},
		{"fieldname": "payee_bank_name", "fieldtype": "Data", "label": "Bank", "insert_after": "payee_gstin"},
		{"fieldname": "a3s_payee_cb", "fieldtype": "Column Break", "insert_after": "payee_bank_name"},
		{"fieldname": "payee_bank_account_no", "fieldtype": "Data", "label": "Account Number", "insert_after": "a3s_payee_cb"},
		{"fieldname": "payee_bank_branch", "fieldtype": "Data", "label": "Branch", "insert_after": "payee_bank_account_no"},
		{"fieldname": "payee_bank_ifsc", "fieldtype": "Data", "label": "IFSC Code", "insert_after": "payee_bank_branch"},
		{"fieldname": "payment_qr_code", "fieldtype": "Attach Image", "label": "Payment QR Code", "insert_after": "payee_bank_ifsc"},
		# Every bank / scanner of the company; the Default row is copied into the payee fields above
		# (overrides/company.validate), which is what the prints read.
		{"fieldname": "a3s_payment_accounts", "fieldtype": "Table", "options": "Company Payment Account", "label": "Bank Accounts and Scanners", "insert_after": "payment_qr_code"},
		{"fieldname": "a3s_customer_care_sb", "fieldtype": "Section Break", "label": "Customer Care", "insert_after": "a3s_payment_accounts", "collapsible": 1,
		 "description": "What the customer's completion file prints: who to call, and where to leave a review."},
		{"fieldname": "google_review_url", "fieldtype": "Data", "options": "URL", "label": "Google Review Link", "insert_after": "a3s_customer_care_sb"},
		# Where a new job's contractors start; each job may name others (or one for both).
		{"fieldname": "default_electrical_contractor", "fieldtype": "Link", "options": "Solar Contractor", "label": "Default Electrical Contractor", "insert_after": "google_review_url"},
		{"fieldname": "default_structure_contractor", "fieldtype": "Link", "options": "Solar Contractor", "label": "Default Structure Contractor", "insert_after": "default_electrical_contractor"},
		{"fieldname": "a3s_customer_care_cb", "fieldtype": "Column Break", "insert_after": "default_structure_contractor"},
		{"fieldname": "support_contacts", "fieldtype": "Table", "options": "Company Support Contact", "label": "Support Contacts", "insert_after": "a3s_customer_care_cb"},
		# Administration > Dealer Management (api/dealer_tasks): the task codes kept from this company's
		# dealers, as a JSON list; blank until an admin saves the page (Accept Customer kept).
		{"fieldname": "a3s_dealer_off_tasks", "fieldtype": "Small Text", "label": "Tasks Kept from Dealers", "hidden": 1,
		 "insert_after": "support_contacts"},
		# Its sales controls and any dealer's own settings, as JSON (api/dealer_tasks.settings).
		{"fieldname": "a3s_dealer_settings", "fieldtype": "Long Text", "label": "Dealer Settings", "hidden": 1,
		 "insert_after": "a3s_dealer_off_tasks"},
		# The print formats this company's PDFs use, per document type (api/print_formats).
		{"fieldname": "a3s_print_formats_sb", "fieldtype": "Section Break", "label": "Print Formats", "insert_after": "a3s_dealer_settings",
		 "collapsible": 1, "description": "The print each document type uses for this company. The Default row is used; a type with no rows prints in the app's standard format."},
		{"fieldname": "a3s_print_formats", "fieldtype": "Table", "options": "Company Print Format", "label": "Print Formats",
		 "insert_after": "a3s_print_formats_sb"},
		# Overrides A3 Sola Settings > Proposal Series Prefix for this company (solar_proposal.series_prefix).
		{"fieldname": "a3s_followup_days", "fieldtype": "Data", "label": "Proposal Follow-up Days", "insert_after": "a3s_print_formats",
		 "description": "Days after sending on which the four follow-up stages fall due, e.g. 0, 1, 3, 7."},
		{"fieldname": "a3s_proposal_series_prefix", "fieldtype": "Data", "label": "Proposal Series Prefix", "insert_after": "a3s_print_formats",
		 "description": "e.g. PRIME-PROP. New proposals are numbered and named with it (PRIME/PROP/26-27/1). Blank: the site's prefix."},
	],
	# --------------------------------------------------------------------- File
	"File": [
		{
			"fieldname": "a3s_document_type",
			# Free text, checked by the portal (portal_attachments.document_types): a project task's
			# own documents ("Portal acknowledgement") are types too, beside DOCUMENT_TYPES.
			"fieldtype": "Data",
			"label": "Document Type",
			"insert_after": "file_name",
			"in_list_view": 1,
			"in_standard_filter": 1,
			"description": "What the attachment is - the KSEB bill, an Aadhaar face, the PAN - as chosen on the portal.",
		},
		# What OCR read from the document, as the record's fields (api/document_evidence): the
		# subsidy eligibility check shows each detail with the document it came from.
		{"fieldname": "a3s_read_values", "fieldtype": "Long Text", "label": "Read by OCR", "read_only": 1,
		 "insert_after": "a3s_document_type", "no_copy": 1,
		 "description": "What OCR read from this document, as {fieldname: value} of the record it is attached to."},
		{"fieldname": "a3s_read_on", "fieldtype": "Datetime", "label": "Read On", "read_only": 1,
		 "insert_after": "a3s_read_values", "no_copy": 1},
	],
	# --------------------------------------------------------------------- Item
	"Item": [
		{
			"fieldname": "is_dcr",
			"fieldtype": "Check",
			"label": "Is DCR (Domestic Content Requirement)",
			"insert_after": "is_fixed_asset",
			"description": "Set on solar modules manufactured in India to DCR standard. Required by subsidy schemes.",
		},
		{"fieldname": "dcr_certificate_no", "fieldtype": "Data", "label": "DCR Certificate No", "insert_after": "is_dcr", "depends_on": "eval:doc.is_dcr"},
		# What the item is, all optional: its make from the Component Make master, and the
		# ratings as written on its datasheet. Voltage and capacity are text because the unit
		# depends on the item - "230 V AC" or "48 V DC", "550 Wp", "5 kW" or "100 Ah".
		{"fieldname": "a3s_spec_sb", "fieldtype": "Section Break", "label": "Specifications", "insert_after": "dcr_certificate_no"},
		{"fieldname": "make", "fieldtype": "Link", "options": "Component Make", "label": "Make", "insert_after": "a3s_spec_sb",
		 "in_standard_filter": 1},
		# An inverter's model: choosing the Item on a package's Inverters row fills its Inverter
		# Model, make, phase and kW (portal_package_edit.js).
		{"fieldname": "model", "fieldtype": "Link", "options": "Inverter Model", "label": "Model", "insert_after": "make",
		 "description": "For an inverter: its model from the Inverter Model master."},
		{"fieldname": "voltage", "fieldtype": "Data", "label": "Voltage", "insert_after": "model",
		 "description": "With its unit, e.g. 230 V AC or 48 V DC."},
		{"fieldname": "capacity", "fieldtype": "Data", "label": "Capacity", "insert_after": "voltage",
		 "description": "With its unit, e.g. 550 Wp, 5 kW or 100 Ah."},
		# An inverter's phase and how it connects: choosing the Item on a package's Inverters row
		# fills them, as the row offers the same choices.
		{"fieldname": "phase", "fieldtype": "Select", "label": "Phase", "options": "\nSingle Phase\nThree Phase",
		 "insert_after": "capacity"},
		{"fieldname": "inverter_topology", "fieldtype": "Select", "label": "Inverter Topology",
		 "options": "\nString\nString with Optimiser\nMicroinverter\nHybrid", "insert_after": "phase",
		 "description": "For an inverter: how it connects."},
		{"fieldname": "a3s_spec_cb", "fieldtype": "Column Break", "insert_after": "inverter_topology"},
		{"fieldname": "specification", "fieldtype": "Small Text", "label": "Specification", "insert_after": "a3s_spec_cb"},
	],
	# --------------------------------------------------------------------- Lead
	"Lead": [
		# Location: the standard `state` field is re-graded to a Link by PROPERTY_SETTERS
		# below, and the district sits beside it. Both are masters rather than free text
		# so a place is chosen once and reports group by it.
		{"fieldname": "district", "fieldtype": "Link", "options": "Indian District",
		 "label": "District", "insert_after": "city",
		 "description": "Districts are offered for the chosen state."},
		# The dealer who brought the lead in: set when a dealer creates it, or when staff choose a
		# dealer as its Lead Owner (overrides/lead). A dealer sees only his own leads
		# (api/partner_scope). Not on the form - Lead Owner offers the dealers.
		{"fieldname": "a3s_dealer", "fieldtype": "Link", "options": "User", "label": "Dealer",
		 "insert_after": "lead_owner", "hidden": 1},
		# Which document each field was read from on the portal - "From KSEB bill" (api/read_from).
		{"fieldname": "a3s_read_from", "fieldtype": "Small Text", "label": "Read From Documents", "hidden": 1,
		 "no_copy": 1, "insert_after": "a3s_dealer",
		 "description": "Which document each field was read from (OCR) on the portal, as {fieldname: document}."},
		# Solar Details lives in its own "Solar" tab, placed right after the Details tab
		# (its last field is `blog_subscriber`, just before ERPNext's `activities_tab`).
		{"fieldname": "a3s_solar_tab", "fieldtype": "Tab Break", "label": "Solar", "insert_after": "blog_subscriber"},
		{"fieldname": "a3s_solar_sb", "fieldtype": "Section Break", "label": "Solar Details", "insert_after": "a3s_solar_tab", "collapsible": 0},
		{"fieldname": "subsidy_scheme", "fieldtype": "Link", "options": "Subsidy Scheme", "label": "Subsidy Scheme", "insert_after": "a3s_solar_sb"},
		{"fieldname": "discom", "fieldtype": "Link", "options": "DISCOM", "label": "DISCOM", "insert_after": "subsidy_scheme"},
		{"fieldname": "discom_section", "fieldtype": "Link", "options": "DISCOM Section", "label": "DISCOM Section", "insert_after": "discom"},
		{"fieldname": "consumer_number", "fieldtype": "Data", "label": "Consumer Number", "insert_after": "discom_section"},
		{"fieldname": "consumer_category", "fieldtype": "Select", "options": CATEGORY, "default": "Residential", "label": "Consumer Category", "insert_after": "consumer_number"},
		{"fieldname": "connection_type", "fieldtype": "Select", "options": "\nSingle Phase\nThree Phase", "label": "Connection Type", "insert_after": "consumer_category"},
		{"fieldname": "a3s_solar_cb", "fieldtype": "Column Break", "insert_after": "connection_type"},
		{"fieldname": "roof_type", "fieldtype": "Link", "options": "Roof Type", "label": "Roof Type", "insert_after": "a3s_solar_cb"},
		{"fieldname": "approx_consumption_units", "fieldtype": "Float", "label": "Approx Units per Cycle", "insert_after": "roof_type"},
		{"fieldname": "avg_monthly_bill", "fieldtype": "Currency", "label": "Avg Monthly Bill", "insert_after": "approx_consumption_units", "in_list_view": 1},
		{"fieldname": "approx_capacity_kw", "fieldtype": "Float", "label": "Proposed System Size (kW)", "insert_after": "avg_monthly_bill", "precision": "3", "in_list_view": 1},
		# Whether the customer means to finance the system. Known at enquiry, long before the
		# quotation carries a lender, and read by the installation's Details tab.
		{"fieldname": "loan_required", "fieldtype": "Select", "options": "\nYes\nNo", "label": "Loan Required", "insert_after": "approx_capacity_kw"},
		{"fieldname": "solar_consumer", "fieldtype": "Link", "options": "Solar Consumer", "label": "Customer", "insert_after": "loan_required", "read_only": 1},
		{"fieldname": "site_survey", "fieldtype": "Link", "options": "Site Survey", "label": "Site Survey", "insert_after": "solar_consumer", "read_only": 1,
		 "description": "The latest site survey of this lead's consumer."},
		{"fieldname": "solar_proposal", "fieldtype": "Link", "options": "Solar Proposal", "label": "Solar Proposal", "insert_after": "site_survey", "read_only": 1},

		# Registered at an event by QR code (Solar Event, api/event_registration): what the
		# visitor told us, and what the stall screen and the event page read.
		{"fieldname": "a3s_event_sb", "fieldtype": "Section Break", "label": "Event Registration", "insert_after": "solar_proposal",
		 "collapsible": 1, "depends_on": "eval:doc.a3s_event"},
		{"fieldname": "a3s_event", "fieldtype": "Link", "options": "Solar Event", "label": "Event", "insert_after": "a3s_event_sb",
		 "read_only": 1, "in_standard_filter": 1, "search_index": 1,
		 "description": "The event the lead last registered at."},
		{"fieldname": "a3s_created_at_event", "fieldtype": "Link", "options": "Solar Event", "label": "Created at Event",
		 "insert_after": "a3s_event", "read_only": 1, "no_copy": 1,
		 "description": "The event whose QR registration made this lead: the leads list shows it as who created the lead."},
		{"fieldname": "a3s_registered_on", "fieldtype": "Datetime", "label": "Registered On", "insert_after": "a3s_created_at_event", "read_only": 1,
		 "no_copy": 1},
		{"fieldname": "a3s_completed_on", "fieldtype": "Datetime", "label": "Registration Completed On",
		 "insert_after": "a3s_registered_on", "read_only": 1, "no_copy": 1,
		 "description": "When the visitor finished the QR form. Registered On is when they first saved their name."},
		{"fieldname": "a3s_interest", "fieldtype": "Select", "options": "\n" + INTEREST, "label": "Property Type",
		 "insert_after": "a3s_completed_on"},
		{"fieldname": "a3s_system_type", "fieldtype": "Select", "options": "\n" + SYSTEM_TYPE, "label": "System Type Wanted",
		 "insert_after": "a3s_interest"},
		{"fieldname": "a3s_call_time", "fieldtype": "Select", "options": "\n" + CALL_TIME, "label": "Best Time to Call",
		 "insert_after": "a3s_system_type"},
		{"fieldname": "a3s_requirements", "fieldtype": "Small Text", "label": "Remarks / Other Requirements",
		 "insert_after": "a3s_call_time",
		 "description": "What the visitor wrote on the event form. For our team only: never printed on the proposal."},
		{"fieldname": "a3s_event_cb", "fieldtype": "Column Break", "insert_after": "a3s_requirements"},
		{"fieldname": "a3s_whatsapp_consent", "fieldtype": "Check", "label": "Agreed to WhatsApp Messages", "insert_after": "a3s_event_cb",
		 "read_only": 1, "no_copy": 1},
		{"fieldname": "a3s_hide_on_screen", "fieldtype": "Check", "label": "Hide from the Stall Screen", "insert_after": "a3s_whatsapp_consent",
		 "no_copy": 1},
		{"fieldname": "a3s_brochure_sent_on", "fieldtype": "Datetime", "label": "Proposal Sent On", "insert_after": "a3s_hide_on_screen",
		 "read_only": 1, "no_copy": 1},
		{"fieldname": "a3s_brochure_sent_via", "fieldtype": "Data", "label": "Proposal Sent Via", "insert_after": "a3s_brochure_sent_on",
		 "read_only": 1, "no_copy": 1},
		{"fieldname": "a3s_estimate", "fieldtype": "Small Text", "label": "Instant Estimate", "insert_after": "a3s_brochure_sent_via",
		 "read_only": 1, "hidden": 1, "no_copy": 1,
		 "description": "The indicative estimate the visitor was shown, as JSON (api/instant_estimate)."},
		{"fieldname": "a3s_registered_from", "fieldtype": "Small Text", "label": "Registered From", "insert_after": "a3s_estimate",
		 "read_only": 1, "hidden": 1, "no_copy": 1,
		 "description": "IP address and browser of the registration, kept as the record of the WhatsApp consent."},

		# Outreach and Outreach Log live in their own "Outreach" tab, right after the Solar tab.
		{"fieldname": "a3s_outreach_tab", "fieldtype": "Tab Break", "label": "Outreach", "insert_after": "a3s_registered_from"},
		{
			"fieldname": "a3s_outreach_sb",
			"fieldtype": "Section Break",
			"label": "Outreach",
			"insert_after": "a3s_outreach_tab",
			"description": (
				"Call status, cadence step and lead status are three separate dimensions. A lead "
				"can be at step 3 of the cadence while the last call went unanswered, and that "
				"combination is exactly what the sales manager needs to see."
			),
		},
		{"fieldname": "call_status", "fieldtype": "Select", "options": "\nNot Answered\nBusy\nSwitched Off\nConnected", "label": "Call Status", "insert_after": "a3s_outreach_sb", "in_standard_filter": 1, "default": "Connected"},
		{"fieldname": "outreach_stage", "fieldtype": "Select", "options": "\n" + CADENCE, "label": "Outreach Stage", "insert_after": "call_status", "in_standard_filter": 1, "default": "Step 1: First Contact"},
		{"fieldname": "solar_lead_status", "fieldtype": "Select", "options": "\n" + LEAD_STATUS, "label": "Lead Status", "insert_after": "outreach_stage", "in_standard_filter": 1, "in_list_view": 1, "default": "In Discussion"},
		{"fieldname": "a3s_outreach_cb", "fieldtype": "Column Break", "insert_after": "solar_lead_status"},
		{"fieldname": "last_message_date", "fieldtype": "Date", "label": "Last Message Date", "insert_after": "a3s_outreach_cb", "default": "Today"},
		{"fieldname": "next_followup_date", "fieldtype": "Date", "label": "Next Follow-up Date", "insert_after": "last_message_date", "in_list_view": 1},
		{
			"fieldname": "followup_status",
			"fieldtype": "Select",
			"options": "OK\nFOLLOW UP DUE",
			"default": "OK",
			"label": "Follow-up Status",
			"insert_after": "next_followup_date",
			"read_only": 1,
			"in_standard_filter": 1,
			"description": "Computed daily. Never editable.",
		},
		{"fieldname": "consecutive_non_connects", "fieldtype": "Int", "label": "Consecutive Non-Connects", "insert_after": "followup_status", "read_only": 1},
		# A proposal for the lead is an outreach event (api/outreach.apply_outreach_state): made,
		# it puts the lead on Step 2 with a follow-up the next day; edited, it moves the follow-up.
		{"fieldname": "proposal_created_on", "fieldtype": "Date", "label": "Proposal Created On", "insert_after": "consecutive_non_connects", "read_only": 1,
		 "description": "Set when a Solar Proposal is made for this lead."},
		{"fieldname": "proposal_updated_on", "fieldtype": "Date", "label": "Proposal Updated On", "insert_after": "proposal_created_on", "read_only": 1,
		 "description": "Set when a Solar Proposal for this lead is made or edited."},
		# The stage of a sent proposal now due (api/outreach.apply_proposal_followup).
		{"fieldname": "a3s_followup_stage", "fieldtype": "Data", "label": "Proposal Follow-up Stage", "insert_after": "proposal_updated_on", "read_only": 1},
		# When the customer said they can talk; it sets the next follow-up until a contact is logged.
		{"fieldname": "a3s_callback_at", "fieldtype": "Datetime", "label": "Customer Available At", "insert_after": "a3s_followup_stage"},
		{"fieldname": "a3s_outreach_log_sb", "fieldtype": "Section Break", "label": "Outreach Log", "insert_after": "proposal_updated_on"},
		{"fieldname": "outreach_log", "fieldtype": "Table", "options": "Outreach Log", "label": "Outreach Log", "insert_after": "a3s_outreach_log_sb"},
		{"fieldname": "outreach_notes", "fieldtype": "Small Text", "label": "Notes / Remarks", "insert_after": "outreach_log"},
	],
	# -------------------------------------------------------------- Opportunity
	"Opportunity": [
		{"fieldname": "a3s_solar_sb", "fieldtype": "Section Break", "label": "Solar Details", "insert_after": "opportunity_type", "collapsible": 1},
		# Hidden: the opportunity's own party is the customer, and one Customer is shown.
		{"fieldname": "solar_consumer", "fieldtype": "Link", "options": "Solar Consumer", "label": "Customer", "insert_after": "a3s_solar_sb", "hidden": 1},
		{"fieldname": "subsidy_scheme", "fieldtype": "Link", "options": "Subsidy Scheme", "label": "Subsidy Scheme", "insert_after": "solar_consumer"},
		{"fieldname": "solar_design_estimate", "fieldtype": "Link", "options": "Solar Design Estimate", "label": "Design Estimate", "insert_after": "subsidy_scheme"},
		{"fieldname": "a3s_solar_cb", "fieldtype": "Column Break", "insert_after": "solar_design_estimate"},
		{"fieldname": "capacity_kw", "fieldtype": "Float", "label": "Capacity (kW)", "insert_after": "a3s_solar_cb", "precision": "3"},
		{"fieldname": "expected_subsidy_amount", "fieldtype": "Currency", "label": "Expected Subsidy", "insert_after": "capacity_kw", "read_only": 1},
		{"fieldname": "net_customer_outflow", "fieldtype": "Currency", "label": "Net Customer Outflow", "insert_after": "expected_subsidy_amount", "read_only": 1},
	],
	# ---------------------------------------------------------------- Quotation
	"Quotation": [
		{"fieldname": "a3s_solar_sb", "fieldtype": "Section Break", "label": "Solar Details", "insert_after": "order_type", "collapsible": 1},
		# Hidden: ERPNext's Customer is the quotation's party, and one Customer is shown.
		{"fieldname": "solar_consumer", "fieldtype": "Link", "options": "Solar Consumer", "label": "Customer", "insert_after": "a3s_solar_sb", "hidden": 1},
		# The customer's salutation, beside the party's name.
		{"fieldname": "salutation", "fieldtype": "Link", "options": "Salutation", "label": "Salutation",
		 "insert_after": "party_name", "fetch_from": "solar_consumer.salutation", "read_only": 1},
		{"fieldname": "solar_design_estimate", "fieldtype": "Link", "options": "Solar Design Estimate", "label": "Design Estimate", "insert_after": "solar_consumer"},
		{"fieldname": "selected_option", "fieldtype": "Data", "label": "Selected Option", "insert_after": "solar_design_estimate", "description": "The Design Estimate Option the customer chose. Mandatory when the estimate quotes more than one."},
		{"fieldname": "subsidy_eligibility_check", "fieldtype": "Link", "options": "Subsidy Eligibility Check", "label": "Eligibility Check", "insert_after": "selected_option"},
		{"fieldname": "solar_proposal", "fieldtype": "Link", "options": "Solar Proposal", "label": "Solar Proposal", "insert_after": "subsidy_eligibility_check"},
		# The version of the proposal it was raised for: each version the client takes is
		# quoted on its own (solar_proposal.create_quotation).
		{"fieldname": "solar_proposal_version", "fieldtype": "Int", "label": "Proposal Version", "insert_after": "solar_proposal",
		 "read_only": 1, "depends_on": "eval:doc.solar_proposal", "no_copy": 1},
		{"fieldname": "a3s_solar_cb", "fieldtype": "Column Break", "insert_after": "solar_proposal_version"},
		{"fieldname": "subsidy_scheme", "fieldtype": "Link", "options": "Subsidy Scheme", "label": "Subsidy Scheme", "insert_after": "a3s_solar_cb", "read_only": 1},
		{"fieldname": "solar_package", "fieldtype": "Link", "options": "Solar Package", "label": "Solar Package", "insert_after": "subsidy_scheme"},
		{"fieldname": "capacity_kw", "fieldtype": "Float", "label": "Capacity (kW)", "insert_after": "solar_package", "read_only": 1, "precision": "3"},
		{"fieldname": "gross_amount", "fieldtype": "Currency", "label": "Gross Amount", "insert_after": "capacity_kw", "read_only": 1},
		{
			"fieldname": "expected_subsidy_to_customer",
			"fieldtype": "Currency",
			"label": "Expected Government Subsidy to Customer",
			"insert_after": "gross_amount",
			"read_only": 1,
			"description": (
				"DISPLAY ONLY. Paid by the government directly to the customer's bank account after "
				"commissioning. It is never our revenue or our liability, and it must never appear "
				"in the items table, the taxes table, or as a discount."
			),
		},
		{"fieldname": "net_payable_by_customer", "fieldtype": "Currency", "label": "Net Payable by Customer", "insert_after": "expected_subsidy_to_customer", "read_only": 1},
		{"fieldname": "estimated_annual_savings", "fieldtype": "Currency", "label": "Estimated Annual Savings", "insert_after": "net_payable_by_customer", "read_only": 1},
		{"fieldname": "simple_payback_years", "fieldtype": "Float", "label": "Simple Payback (years)", "insert_after": "estimated_annual_savings", "read_only": 1, "precision": "2"},
		# The chosen option as the proposal finalised it - details, bill of materials, terms -
		# shown, not typed. Drawn by the form script from the design estimate.
		{"fieldname": "a3s_option_sb", "fieldtype": "Section Break", "label": "Quotation Details", "insert_after": "simple_payback_years"},
		{"fieldname": "a3s_option_html", "fieldtype": "HTML", "label": "Option Details", "insert_after": "a3s_option_sb"},

		{
			"fieldname": "a3s_statutory_sb",
			"fieldtype": "Section Break",
			"label": "Statutory & Net Meter",
			"insert_after": "a3s_option_html",
			"collapsible": 1,
			"description": (
				"A reimbursement, not revenue. These never enter the items or taxes tables - they "
				"print as a separate advisory block, exactly as the client's proposal prints its "
				"KSEBL Expenses table below the project cost."
			),
		},
		{"fieldname": "net_meter_mode", "fieldtype": "Select", "options": "\nPurchased by Customer\nAvailed from DISCOM on Rental", "label": "Net Meter Mode", "insert_after": "a3s_statutory_sb", "read_only": 1},
		{"fieldname": "kseb_application_fee", "fieldtype": "Currency", "label": "Application Fee", "insert_after": "net_meter_mode", "read_only": 1},
		{"fieldname": "kseb_registration_fee", "fieldtype": "Currency", "label": "Registration Fee", "insert_after": "kseb_application_fee", "read_only": 1},
		{"fieldname": "a3s_statutory_cb", "fieldtype": "Column Break", "insert_after": "kseb_registration_fee"},
		{"fieldname": "kseb_registration_refundable", "fieldtype": "Currency", "label": "Registration Refundable", "insert_after": "a3s_statutory_cb", "read_only": 1},
		{"fieldname": "net_meter_charge", "fieldtype": "Currency", "label": "Net Meter Charge", "insert_after": "kseb_registration_refundable", "read_only": 1},
		{"fieldname": "statutory_total", "fieldtype": "Currency", "label": "Statutory Total", "insert_after": "net_meter_charge", "read_only": 1},

		{"fieldname": "a3s_finance_sb", "fieldtype": "Section Break", "label": "Finance", "insert_after": "statutory_total", "collapsible": 1},
		# The lead's answer to "Loan required?", copied on every save of a draft (overrides
		# quotation.loan_from_lead) - shown, not set here; it changes no price.
		{"fieldname": "is_financed", "fieldtype": "Check", "label": "Loan Required", "insert_after": "a3s_finance_sb",
		 "read_only": 1, "description": "From the lead's Loan Required. Change it on the lead (or later on the project)."},
		{"fieldname": "lender", "fieldtype": "Data", "label": "Lender", "insert_after": "is_financed", "depends_on": "eval:doc.is_financed"},
		{"fieldname": "lender_branch", "fieldtype": "Data", "label": "Branch", "insert_after": "lender", "depends_on": "eval:doc.is_financed"},
		{"fieldname": "loan_scheme", "fieldtype": "Select", "options": "\nPM Surya Ghar via Jan Samarth\nBank Own Scheme\nOther", "label": "Loan Scheme", "insert_after": "lender_branch", "depends_on": "eval:doc.is_financed"},
		{"fieldname": "a3s_finance_cb", "fieldtype": "Column Break", "insert_after": "loan_scheme"},
		{"fieldname": "jan_samarth_id", "fieldtype": "Data", "label": "Jan Samarth ID", "insert_after": "a3s_finance_cb", "depends_on": "eval:doc.is_financed"},
		{"fieldname": "loan_sanction_no", "fieldtype": "Data", "label": "Loan Sanction No", "insert_after": "jan_samarth_id", "depends_on": "eval:doc.is_financed"},
		{"fieldname": "sanctioned_amount", "fieldtype": "Currency", "label": "Sanctioned Amount", "insert_after": "loan_sanction_no", "depends_on": "eval:doc.is_financed"},
		{
			"fieldname": "finance_status",
			"fieldtype": "Select",
			"options": "Not Applied\nApplied\nSanctioned\nRejected\nDisbursed (Advance)\nDisbursed (Full)",
			"default": "Not Applied",
			"label": "Finance Status",
			"insert_after": "sanctioned_amount",
			"depends_on": "eval:doc.is_financed",
		},
	],
	# ----------------------------------------------------------- Quotation Item
	"Quotation Item": [
		{"fieldname": "solar_package", "fieldtype": "Link", "options": "Solar Package", "label": "Solar Package", "insert_after": "item_name", "read_only": 1},
		{"fieldname": "package_option", "fieldtype": "Data", "label": "Package Option", "insert_after": "solar_package", "read_only": 1, "description": "Which inverter option of the package this line prices."},
	],
	# Sales Order: ERPNext's own form, with only the customer's salutation shown beside the
	# name. It is linked to its quotation by ERPNext's item rows (prevdoc_docname), which is
	# how the handoff finds the consumer; the salutation comes from the ERPNext Customer, which
	# the Solar Consumer keeps in step (solar_consumer.sync_salutation).
	"Sales Order": [
		{"fieldname": "salutation", "fieldtype": "Link", "options": "Salutation", "label": "Salutation",
		 "insert_after": "customer", "fetch_from": "customer.salutation", "read_only": 1},
	],
}


#: Standard fields this module re-grades rather than duplicates. A Custom Field that
#: repeats a fieldname the doctype already ships is a second DocField with the same name,
#: which breaks every app that later validates that doctype; a Property Setter changes the
#: standard field in place, which is what is meant here.
#:
#: `Lead.state` ships as free text. It becomes a Link to Indian State - whose records are
#: named by the state itself, so the stored value is still "Kerala" and ERPNext's address
#: handling reads exactly what it read before.
PROPERTY_SETTERS = [
	{"doctype": "Lead", "fieldname": "state", "property": "fieldtype", "value": "Link", "property_type": "Data"},
	{"doctype": "Lead", "fieldname": "state", "property": "options", "value": "Indian State", "property_type": "Text"},
	{"doctype": "Lead", "fieldname": "state", "property": "default", "value": "Kerala", "property_type": "Text"},
	{"doctype": "Lead", "fieldname": "city", "property": "label", "value": "City / Town", "property_type": "Data"},
	# What a new lead most often is: a client, from social media, being qualified, asking about
	# the product. The desk form and the portal's create and edit forms start from these.
	{"doctype": "Lead", "fieldname": "type", "property": "default", "value": "Client", "property_type": "Text"},
	{"doctype": "Lead", "fieldname": "source", "property": "default", "value": "Social Media - NEXIT", "property_type": "Text"},
	{"doctype": "Lead", "fieldname": "qualification_status", "property": "default", "value": "In Process", "property_type": "Text"},
	{"doctype": "Lead", "fieldname": "request_type", "property": "default", "value": "Product Enquiry", "property_type": "Text"},
	# A Product Bundle's parent is the bundle's own name, as the team calls it.
	{"doctype": "Product Bundle", "fieldname": "new_item_code", "property": "label", "value": "Bundle Name", "property_type": "Data"},
]

#: The Lead Source a new lead defaults to (PROPERTY_SETTERS): made where it is missing.
DEFAULT_LEAD_SOURCE = "Social Media - NEXIT"
