# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The lender's EHS guidance checklist, transcribed verbatim.

Question text is stored exactly as the lender writes it, because it prints on the report
the bank receives. Do not paraphrase these when editing.

Source: the client's "RTS Vendor Feasibility Report PG 2" — the guidance checklist and
consumer education for verification of adequacy on Environmental, Health and Safety
requirements during appraisal and monitoring of a rooftop solar project funded under the
bank's residential rooftop solar programme.
"""

EHS_QUESTIONS = [
	# --- go / no-go ----------------------------------------------------------
	{
		"code": "EHS-GNG-01",
		"phase": "Go/No-Go",
		"expected": "Yes",
		"blocking": True,
		"text": (
			"Confirm that roofing material where the rooftop solar system is installed does not "
			"contain any carcinogenic material like broken or dilapidated asbestos."
		),
	},
	# --- proposal appraisal --------------------------------------------------
	{
		"code": "EHS-APP-01",
		"phase": "Proposal Appraisal",
		"expected": "",
		"text": (
			"Whether the proposal requires lopping/pruning of tree branches to ensure a shadow-free "
			"area on the roof. If yes, state whether permissions are obtained from competent "
			"authorities for periodic lopping/pruning of trees."
		),
	},
	{
		"code": "EHS-APP-02",
		"phase": "Proposal Appraisal",
		"expected": "Yes",
		"text": (
			"Whether access is available on a 24 x 365 basis (all days of the year irrespective of "
			"public holidays and Sundays)."
		),
	},
	{
		"code": "EHS-APP-03",
		"phase": "Proposal Appraisal",
		"expected": "Yes",
		"text": (
			"Whether structural safety of the building, present condition of roof for leakages "
			"and/or cracks and adequacy of roof drainage has been assessed."
		),
	},
	{
		"code": "EHS-APP-04",
		"phase": "Proposal Appraisal",
		"expected": "Yes",
		"text": (
			"Whether the consent from residents/owners/general body has been secured, and whether "
			"the residents are informed about the timelines of the construction process."
		),
	},
	{
		"code": "EHS-APP-05",
		"phase": "Proposal Appraisal",
		"expected": "Yes",
		"text": (
			"Whether the proposal includes estimated water requirements for washing of panels and "
			"dependable arrangements to draw or share water from the same water connection or "
			"overhead tanks with the owner of the building."
		),
	},
	{
		"code": "EHS-APP-06",
		"phase": "Proposal Appraisal",
		"expected": "",
		"text": (
			"Does the loan include financial assistance for batteries? If yes, an undertaking is "
			"required for compliance with the Batteries (Management) Rules 2021 and amendments."
		),
	},
	# --- installation and operation -----------------------------------------
	{
		"code": "EHS-INS-01",
		"phase": "Installation & Operation",
		"expected": "Yes",
		"text": (
			"Electrical Safety Approval: whether earthing of all plant and equipment components has "
			"been made and tested by an approved competent agency, with certification from the Chief "
			"Electrical Inspector to Government where applicable for the system size."
		),
	},
	# --- installer advisory --------------------------------------------------
	{
		"code": "EHS-ADV-01",
		"phase": "Installer Advisory",
		"expected": "",
		"text": (
			"Whether the installer has accreditation of ISO 14000 or OHSAS 18001, or has received "
			"any recognition for environmentally friendly initiatives or best EHS practices."
		),
	},
	{
		"code": "EHS-ADV-02",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"All safety provisions like rubber mats, electric shock chart, first aid box, fire "
			"extinguishers to handle all types of fire (ABC type of required capacity) and sand "
			"buckets are provided/installed at appropriate locations."
		),
	},
	{
		"code": "EHS-ADV-03",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"Provisions to provide safety wear like boots, hard hats (helmets), gloves and safety "
			"belts for personnel while working at heights have been included in the proposal."
		),
	},
	{
		"code": "EHS-ADV-04",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"All personnel deployed for installation, operation and maintenance are provided with "
			"basic training in first aid and firefighting."
		),
	},
	{
		"code": "EHS-ADV-05",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"All personnel deployed for installation, operation and maintenance (unskilled, "
			"semi-skilled and skilled) are paid at least minimum wages as per the applicable Minimum "
			"Wages Act of the Government of India."
		),
	},
	{
		"code": "EHS-ADV-06",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"All personnel deployed for installation and O&M are covered under a workmen compensation "
			"insurance policy, the Employee Provident Fund Act, the Gratuity Act etc. as applicable."
		),
	},
	{
		"code": "EHS-ADV-07",
		"phase": "Installer Advisory",
		"expected": "Yes",
		"text": (
			"End consumers have been sensitised to the potential safety issues in installing rooftop "
			"solar plants."
		),
	},
]

#: How each question prints on page 2 of the vendor feasibility report, word for word as the
#: client's "RTS Vendor Feasibility Report PG 2" has it: (requirement, the bank's guidance,
#: the bank's review and monitoring).
EHS_PRINT = {
	"EHS-GNG-01": (
		"Confirm that Roofing material where the rooftop solar system is installed does not contain any "
		"carcinogenic material like broken or dilapidated Asbestos.", "", ""),
	"EHS-APP-01": (
		"Whether the GRPV proposal requires lopping/pruning of tree branches to ensure a shadow-free area on "
		"the roof. If yes, state whether permissions are obtained from competent authorities for periodic "
		"lopping/pruning of trees",
		"If yes, check validity and conditions imposed on proponent by a competent authority, if any. If not, "
		"ensure first disbursement is released subject to the submission of valid permissions for loping "
		"/Pruning of trees.",
		"Review compliance with permissions including conditions if any by proponent."),
	"EHS-APP-02": (
		"Whether access is available on a 24 X 365 (all days of the year irrespective of public holidays and "
		"Sundays).",
		"If not, seek details of alternative safe access along with permission from owner.",
		"Review the safety of the alternate access to the roof through site inspections."),
	"EHS-APP-03": (
		"Whether structural safety of the building, present condition of roof for leakages and/ or cracks and "
		"adequacy of roof drainage has been assessed",
		"Seek a structural safety and roof condition certificate from a certified/approved Chartered Engineer / "
		"Architect/ Competent person along with an action plan for rectifications and responsibilities if any "
		"required. If not, ensure the certificate is submitted by proponent prior to the first disbursement of "
		"the loan.",
		"Check the validity, review the adequacy of arrangements."),
	"EHS-APP-04": (
		"Whether the consent from residents / owners/ general body has been secured? Whether the residents are "
		"informed about the timelines of the construction process?",
		"If yes, please verify the consent document arrangements for maintaining secure and non-intrusive access "
		"to the installation site made and agreed with roof user/RWA. If not, ensure the first disbursement is "
		"released subject to the submission of a valid document. The developer should also submit the timelines "
		"for construction activities",
		"Review compliance with permissions by project proponent through site inspection."),
	"EHS-APP-05": (
		"Whether proposal includes estimated water requirements for washing of panels and dependable arrangements "
		"to draw or share water from the same water connection or overhead tanks with owner of the building",
		"Seek details of water requirements and its sources along with required permissions from competent "
		"authorities, if any required.",
		"Review the adequacy of arrangements through monitoring."),
	"EHS-APP-06": (
		"Does the loan include financial assistance for batteries?",
		"If yes, ensure that undertaking is available for compliance with current Batteries (Management) Rules "
		"2021 and amendments thereof",
		"Check whether an agreement with authorized recycler is in place."),
	"EHS-INS-01": (
		"Electrical Safety Approval: Whether earthing of all plant and equipment / components under GRPV as per "
		"Indian Electricity Act,1956 and amended up to 2000 has been made and tested by an approved competent "
		"agency",
		"Seek certification from Chief Electrical Inspector to Government (CIG), if applicable for the rooftop "
		"solar system size as defined in the respective state (or central) regulations.",
		"The undertaking will be taken from the proponent for compliance of the condition."),
	"EHS-ADV-01": (
		"Whether the proponent / installer has accreditation of ISO 14000, OHSAS 18001 or has received any "
		"recognitions for environmentally friendly initiatives or best EHS practices",
		"If yes, seek details of valid certifications and or recognitions. Accreditation(s) give an indication "
		"to institutional the capacity of the proponent to EHS requirements.", ""),
	"EHS-ADV-02": (
		"All safety provisions like provision of rubber mats, electric shock chart, first aid box, fire "
		"extinguishers to handle all types of fire (ABC type of required capacity), sand buckets, etc. should be "
		"provided/installed at appropriate locations",
		"Seek details of safety measures/provisions mandatorily provided prior to testing, trial run and "
		"commercial operations of GRPV facility.",
		"Assess adequacy and review the safety provisions including exit routes provided and procedures followed "
		"during site inspections and monitoring."),
	"EHS-ADV-03": (
		"The provisions to provide safety wear. like boots, hard hats (helmets), gloves, safety belts for "
		"personnel while working at heights among others have been included in the proposal.",
		"Seek details of safety measures/provisions mandatorily provided to all workforce deployed on-site to "
		"ensure the safety of personnel at work.",
		"Assess adequacy and review the safety provisions provided and procedures followed during site "
		"inspections and periodic monitoring."),
	"EHS-ADV-04": (
		"All personnel deployed for Installation / Operation and Maintenance are provided with basic training in "
		"first aid and firefighting.",
		"An undertaking from the proponent that they will ensure that personnel deployed for Installation / O&M "
		"has a basic knowledge about first aid and fire-fighting instruments", ""),
	"EHS-ADV-05": (
		"All personnel deployed for Installation / Operation and Maintenance (Unskilled, semiskilled and skilled) "
		"should be paid at minimum wages as per applicable Minimum Wages Act of Government of India.",
		"An undertaking from the Proponent, that they will ensure compliance of applicable Minimum Wages Act.", ""),
	"EHS-ADV-06": (
		"All personnel deployed for Installation / O&M are covered under workmen compensation insurance policy, "
		"EPF (Employee Provident Fund) Act, Gratuity Act etc. as may be applicable or relevant",
		"An undertaking from proponent they will ensure that all personnel deployed for Installation/ O&M "
		"personnel will be covered with workmen compensation insurance policy and are provided with benefits of "
		"any other applicable acts.",
		"The adequacy of insurances to be checked."),
	"EHS-ADV-07": (
		"End consumers have been sensitized to the potential safety issues in installing solar rooftop plants",
		"Share material about potential safety hazards, and likely restriction to activity in the areas where "
		"plant and machinery are to be installed/stored.",
		"Review compliance of Safety measures through site inspection."),
}
