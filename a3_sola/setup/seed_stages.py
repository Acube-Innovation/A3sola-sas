# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The thirty tasks of a rooftop job, transcribed from how the client actually works.

Not a chain. The old model ran twenty stages in a fixed order and would not let the next
one start until the previous one had its evidence; the client buys the stamp paper while the
portal registration is pending and pays the Form 1 fee whenever the section office is open.
So these are independent tasks: any of them can be done at any time, each is executed in the
document that represents it (`task_doctype`), and the installation records which document
did the work.

Tasks a job does not need are created as Skipped with the reason recorded rather than
omitted - an auditor asking why there is no inspectorate certificate sees the answer on the
record - and a skipped task can be un-skipped the moment somebody opens a document for it.

Every task lists the documents it is expected to produce. Those become rows in the
installation's document register; nothing gates on them any more.
"""

#: Roles that own tasks by default. The assignee is prefilled from the first holder.
OPS = "Solar Operations Executive"
DOCS = "Solar Documentation Officer"
SITE = "Solar Site Engineer"
LIAISON = "Solar Liaison Officer"

#: Activity scopes - who a task is carried out with. A row cannot be saved without one.
COMPANY = "Company Activity"
KSEB = "KSEB Activity"
SCHEME = "Scheme Activity"
BANK = "Bank Activity"

#: The scope each task is seeded with. Seeded once: a scope changed on the template stays.
SCOPES = {
	"ORD": COMPANY, "FRM1": KSEB, "F1PAY": KSEB, "NPA": SCHEME, "ACPT": SCHEME, "DAL": SCHEME, "LOAN": BANK, "ADV": COMPANY,
	"STMP": KSEB, "DSGN": COMPANY, "SDSGN": COMPANY, "SPROC": COMPANY, "IWOS": COMPANY, "PROC": COMPANY, "DISP": COMPANY,
	"SUPINV": COMPANY, "SERIAL": COMPANY,
	"MATL": COMPANY, "IWOI": COMPANY, "PORTUPD": SCHEME, "CEIG": KSEB,
	"FRM2": KSEB, "KFORMS": KSEB, "F2PAY": KSEB, "COMM": KSEB, "KTST": KSEB, "MTR": KSEB, "MTRPAY": KSEB,
	"BCOM": BANK, "BAL": COMPANY, "PCOM": COMPANY, "CFILE": COMPANY, "REVIEW": COMPANY, "SUBREQ": SCHEME,
	"CORR": SCHEME, "DBT": SCHEME,
}


#: Who a task is first assigned to on a new job, as a position on the job (resolved by
#: api/task_assignees.py). Seeded once: the business changes it on the template after that.
PROJECT_ENGINEER = "Project Engineer"
PROJECT_MANAGER = "Project Manager"
SALES_COORDINATOR = "Sales Co-ordinator"
LEAD_OWNER = "Lead Owner"
ACCOUNTS = "Accounts"
CONTRACTOR = "Contractor"
DEFAULT_ASSIGNEES = {
	"ADV": LEAD_OWNER, "REVIEW": LEAD_OWNER,
	"NPA": SALES_COORDINATOR, "ACPT": SALES_COORDINATOR, "FRM1": SALES_COORDINATOR, "DAL": SALES_COORDINATOR,
	"PORTUPD": PROJECT_MANAGER, "SUBREQ": PROJECT_MANAGER, "CORR": PROJECT_MANAGER, "DBT": PROJECT_MANAGER,
	"BAL": ACCOUNTS, "PCOM": ACCOUNTS, "SUPINV": ACCOUNTS,
	"IWOS": CONTRACTOR,
	"SPROC": PROJECT_MANAGER,
}  # every other task: the Project Engineer

#: The work the customer's first payment - any amount - starts on that day, each due its SLA
#: later, to the person its template names (Assign to) else its position
#: (api/stages.start_on_advance). Jan Samarth and the loan papers only on a bank-loan job.
START_ON_ADVANCE = ("NPA", "ACPT", "DAL", "FRM1", "F1PAY", "STMP", "DSGN", "SDSGN", "LOAN")

#: Before the first payment: the order and the advance itself.
BEFORE_ADVANCE = ("ORD", "ADV")
#: On a job the customer pays (not financed), started with the order, ahead of the advance:
#: Form 1 - the customer is asked for the advance once it is submitted (api/payment_followup).
WITH_ORDER_IF_SELF_FUNDED = ("FRM1",)

#: The work that waits for half the project value, confirmed by Accounts - unless an
#: Operations Manager exempts the job (api/stages.check_half_paid): every task after the
#: first payment's, but Form 2 and its fee (NEXT_AFTER_FORM1).
HALF_PAID_PERCENT = 50
#: Each started once a task is completed, on that day: {task: the task it follows}.
NEXT_AT_HALF = {"SERIAL": ("SUPINV",), "BAL": ("IWOI",)}
#: Not held for half: Form 2 follows the Form 1 fee and its fee follows it, since Form 1 lapses
#: thirty days after its fee - a bank loan paid late must not let it. {task: the task it follows}
NEXT_AFTER_FORM1 = {"FRM2": ("F1PAY",), "F2PAY": ("FRM2",)}
#: Started the day the half is in - all of them together, each due its SLA later.
START_AT_HALF = (
	"SPROC", "PROC", "DISP", "IWOS", "IWOI", "SUPINV", "MATL", "KFORMS", "MTR",
	"PORTUPD", "CEIG", "COMM", "PCOM", "KTST", "MTRPAY", "BCOM", "CFILE", "REVIEW", "SUBREQ", "CORR", "DBT",
)
HALF_PAID_TASKS = START_AT_HALF + tuple(NEXT_AT_HALF)

#: A task's SLA when nothing says otherwise.
DEFAULT_SLA = 3
#: Meter Purchase takes longer when the meter is bought from KSEB: {its Meter Source: days}.
MTR_SLA = {"KSEB": 15}


def _task(code, name, owner_type, sla_days, task_doctype, *, role=OPS, is_mandatory=1,
          applicability="Always", threshold_kw=0, task_type=None, due_anchor_task=None,
          due_anchor_days=0, documents=(), description=""):
	return {
		"code": code,
		"name": name,
		"activity_scope": SCOPES[code],
		"owner_type": owner_type,
		"sla_days": sla_days,
		"task_doctype": task_doctype,
		"task_type": task_type,
		"default_assignee_role": role,
		"default_assignee": DEFAULT_ASSIGNEES.get(code, PROJECT_ENGINEER),
		"is_mandatory": is_mandatory,
		"applicability": applicability,
		"threshold_kw": threshold_kw,
		"due_anchor_task": due_anchor_task,
		"due_anchor_days": due_anchor_days,
		"documents": list(documents),
		"description": description,
	}


TASKS = [
	_task("ORD", "Order Received", "Internal", 3, "Sales Order",
	      documents=[("Signed consumer-vendor agreement", 1, "MNRE-CONSUMER-VENDOR-AGREEMENT"),
	                 ("Customer KYC documents", 1, None), ("Sales order", 0, None)],
	      description="The sales order is submitted and the job opens. KYC documents are fetched "
	                  "from the consumer record onto the order."),
	_task("FRM1", "Form 1 Generation", "Internal", 1, "Installation Task", role=DOCS,
	      task_type="FRM1", documents=[("Annexure / Form 1", 1, "KSEB-FORM-1")],
	      description="KSEBL Form 1 generated and submitted to the section office."),
	_task("F1PAY", "Form 1 Payment", "Internal", 2, "Statutory Fee Payment",
	      task_type="Application Fee", documents=[("Application fee receipt", 1, None)],
	      description="Application fee paid. Paying it starts the thirty-day window for Form 2."),
	_task("NPA", "PM Surya Ghar Portal Registration", "Internal", 1, "Portal Application", role=DOCS,
	      applicability="Subsidised Only", task_type="National Portal",
	      documents=[("Portal acknowledgement", 1, None),
	                 # What the portal gives back as the application goes on (api/portal_attachments.OFFERED).
	                 ("Feasibility Report", 0, None),
	                 ("E-Token", 0, None),
	                 ("Net Meter Agreement", 0, None)],
	      description="Consumer registered on the national portal; application id recorded."),
	# The customer accepted on the PM Surya Ghar portal for a loan, with the quotation in the
	# RIM format (api/loan_print.quotation) and the consumer-vendor agreement word for word
	# (api/vendor_agreement_print). Second in the PM Surya Ghar column, shown only on a job
	# that takes a loan. (No Net Metering Agreement: the team does not use it here.)
	_task("ACPT", "Accept Customer", "Internal", 1, "Installation Task", role=DOCS, task_type="ACPT",
	      applicability="Financed Sales Only",
	      # The site photo is fetched where it already is, as one picture - a collage when the
	      # site has several (api/portal_tasks.site_photo_rows).
	      documents=[("Bank Quotation", 1, "BANK-QUOTATION"),
	                 ("Consumer-vendor agreement", 1, "MNRE-CONSUMER-VENDOR-AGREEMENT"),
	                 ("Pre-installation site photo", 1, None)],
	      description="The customer accepted on the PM Surya Ghar portal for the loan; the RIM quotation "
	                  "and the consumer-vendor agreement generated for them to sign, with the site photo."),
	# The loan's approval on the Jan Samarth portal: PM Surya Ghar work, shown only on a job
	# that takes a loan (the board leaves it out otherwise, as it does the Bank column).
	_task("DAL", "Jan Samarth", "Bank", 1, "Installation Task", role=DOCS, task_type="DAL",
	      applicability="Financed Sales Only",
	      # The site photo and the RIM quotation are fetched where they already are: the photo from
	      # the customer, lead, site survey or proposal, one picture or a collage
	      # (api/portal_tasks.site_photo_rows), the quotation printed from the job's own.
	      documents=[("Digital Approval Letter", 1, None),
	                 ("Pre-installation site photo", 1, None),
	                 ("Bank Quotation", 1, "BANK-QUOTATION")],
	      description="The digital approval letter for the loan, from the Jan Samarth portal."),
	_task("LOAN", "Loan Documents", "Bank", 3, "Loan Application", role=DOCS,
	      applicability="Financed Sales Only",
	      documents=[("Bank covering letter - loan application", 1, "BANK-COVERING-LOAN"),
	                 ("Vendor feasibility report", 1, "BANK-VENDOR-FEASIBILITY"),
	                 ("EHS guidance checklist", 1, "BANK-EHS-CHECKLIST"),
	                 ("Project proposal", 0, None), ("Sanction letter", 1, None)],
	      description="Covering letter, feasibility report and proposal sent to the lender; "
	                  "sanction recorded."),
	_task("ADV", "Advance Payment", "Customer", 3, "Installation Task", task_type="ADV",
	      documents=[("Advance receipt or bank advice", 0, None), ("Payment statement", 0, "PAYMENT-STATEMENT")],
	      description="Advance received - from the customer, or from the bank once the loan "
	                  "is sanctioned."),
	_task("STMP", "Stamp Paper Purchase", "Internal", 2, "Solar Agreement",
	      documents=[("Stamp paper data sheet", 0, "STAMP-PAPER-DATA"), ("Stamp paper scan", 0, None)],
	      description="Stamp paper bought for the net-metering agreement; serial and value recorded."),
	# The design is frozen in two: the system (material BOM, single line diagram) and the
	# structure it stands on (structure BOM, drawing) - each on its own page (api/design_freeze).
	_task("DSGN", "Solar Design Freeze", "Internal", 3, "Installation Task", role=SITE, task_type="DSGN",
	      documents=[("Bill of materials", 1, "BOM-SUMMARY"), ("Approved single line diagram", 0, None)],
	      description="Material BOM verified and frozen; single line diagram approved; BOM issued as PDF."),
	_task("SDSGN", "Structural Design Freeze", "Internal", 3, "Installation Task", role=SITE, task_type="SDSGN",
	      documents=[("Structure drawing", 0, None)],
	      description="Structure BOM for the roof verified and frozen; structure drawing approved."),
	_task("SPROC", "Structure Material Procurement", "Internal", 1, "Installation Task", role=SITE,
	      task_type="SPROC", documents=[("Structure material bill", 0, None)],
	      description="The structure's material - pipes, consumables, bolts and caps - bought to the "
	                  "package's structure BOM for the roof type and panel capacity."),
	_task("PROC", "Material Procurement", "Internal", 1, "Installation Task", task_type="PROC",
	      documents=[("Material purchase list", 0, None)],
	      description="The system's material - panels, inverter, cables, earthing, clamps, fasteners, "
	                  "conduit - bought to the package's bill of materials, delivered to the site "
	                  "location captured at survey."),
	_task("DISP", "Material Dispatch", "Internal", 2, "Delivery Note",
	      documents=[("Delivery note", 0, None), ("Serial manifest", 0, None)],
	      description="Materials dispatched to the customer site with serial numbers recorded."),
	# The supplier's bill for the material, once it is on its way (api/supplier_bill): read
	# from the bill's PDF into an ERPNext Purchase Invoice on the job.
	_task("SUPINV", "Supplier Invoice", "Internal", 2, "Purchase Invoice", documents=[("Supplier tax invoice", 0, None)],
	      description="The supplier's bill for the job's material read from its PDF and entered as "
	                  "a Purchase Invoice."),
	# The work orders follow the dispatch: the material is on site before the crews are.
	_task("IWOS", "Work Order - Structure", "Internal", 4, "Installation Work Order", role=SITE,
	      task_type="Structure", documents=[("Structure photographs", 0, None)],
	      description="Structure erection ordered to employees or a contractor."),
	_task("IWOI", "Work Order - Installation", "Internal", 5, "Installation Work Order", role=SITE,
	      task_type="Installation", documents=[("Geo-tagged installation photographs", 1, None)],
	      description="Installation ordered and executed; photographs carry GPS coordinates."),
	# The job's serial numbers, listed after the work orders and once the bill is in (api/serial_entry): fetched from the
	# supplier's bill where it lists them, read off a photo of the labels, or typed.
	_task("SERIAL", "Enter Serial Numbers", "Internal", 1, "Installation Task", documents=[("Serial number labels", 0, None)],
	      description="The modules', inverters' and other equipment's serial numbers entered on the job's "
	                  "register - from the supplier's invoice, a photo of the labels, or typed."),
	_task("MATL", "Serials to Electrical Contractor", "Internal", 1, "Material Dispatch Notice",
	      is_mandatory=0, documents=[("Completion report data sheet", 1, "COMPLETION-REPORT-DATA")],
	      description="Material and serial details mailed to the electrical contractor in the "
	                  "completion-report format."),
	# The customer pays in the phases of the package's payment terms (api/payment_tasks):
	# the advance, after installation, after commissioning - each with what is still unpaid.
	_task("BAL", "Payment after Installation", "Customer", 1, "Installation Task", task_type="BAL",
	      documents=[("Balance receipt or bank advice", 0, None), ("Payment statement", 0, "PAYMENT-STATEMENT")],
	      description="The payment due once the plant is installed, with anything unpaid from the advance."),
	_task("PORTUPD", "Installation Update on Portal", "Internal", 3, "Installation Task", role=DOCS,
	      applicability="Subsidised Only", task_type="PORTUPD",
	      documents=[("DCR certificate", 1, None), ("Portal acknowledgement", 0, None)],
	      description="Installation details updated on the national portal with the DCR document."),
	_task("CEIG", "Inspectorate Approval", "Inspectorate", 3, "Portal Application", role=LIAISON,
	      applicability="Above Capacity Threshold", threshold_kw=10,
	      task_type="Electrical Inspectorate",
	      documents=[("Electrical inspectorate certificate", 1, None)],
	      description="Chief Electrical Inspectorate approval, where the capacity requires one."),
	# Form 2 and Form 3 are two submissions: Form 2 within thirty days of the Form 1 fee, its
	# registration fee, then Form 3 - the completion papers, with the executed agreement.
	_task("FRM2", "Form 2 Submission", "Internal", 1, "Document Pack", role=DOCS,
	      task_type="KSEB Form 2",
	      # Form 2's enclosures: the KSEB bill, the SLD and the meter test certificate are shown from
	      # where they are filed (api/portal_tasks.form2_rows); the panel and inverter papers here.
	      documents=[("Annexure / Form 2", 1, "KSEB-FORM-2"),
	                 ("Solar Panel Test Certificate", 1, None),
	                 ("Solar Panel Data Sheet", 1, None),
	                 ("Inverter Data Sheet", 1, None),
	                 ("AE acknowledged Form 2", 0, None)],
	      description="Form 2 generated and submitted to the section office within thirty days of "
	                  "the Form 1 fee."),
	_task("F2PAY", "Form 2 Payment", "Internal", 2, "Statutory Fee Payment",
	      task_type="Registration Fee", documents=[("Registration fee receipt", 1, None)],
	      description="Registration fee paid; eighty percent of the base is refundable later."),
	_task("KFORMS", "Form 3 Submission", "Internal", 5, "Document Pack", role=DOCS,
	      task_type="KSEB Form 3",
	      documents=[("KSEB Solar Agreement", 1, "KSEB-NETMETER-AGREEMENT"),
	                 ("Annexure / Form 3", 1, "KSEB-FORM-3"),
	                 ("Covering letter to the Assistant Engineer", 1, "KSEB-COVERING-COMPLETION"),
	                 ("Request for allocation of bidirectional meter", 1, "KSEB-NETMETER-REQUEST"),
	                 ("Installation and inverter testing checklist", 1, "KSEB-TESTING-CHECKLIST")],
	      description="Agreement, Form 3, covering letter, net meter request and checklist generated "
	                  "and submitted to the section office."),
	_task("COMM", "Commissioning", "DISCOM", 3, "Commissioning Report", role=SITE,
	      documents=[("Commissioning certificate", 1, None),
	                 ("Commissioning certificate (customer)", 0, "CUST-COMMISSIONING-CERTIFICATE"),
	                 ("Customer handover pack", 0, "CUST-HANDOVER-PACK")],
	      description="Plant commissioned; certificate, net meter serial and readings recorded."),
	_task("PCOM", "Payment after Commissioning", "Customer", 3, "Installation Task",
	      documents=[("Commissioning payment receipt or bank advice", 0, None), ("Payment statement", 0, "PAYMENT-STATEMENT")],
	      description="The last payment, once the plant is commissioned, with anything still unpaid."),
	_task("KTST", "DISCOM Inspection & Pre-Energisation Test", "DISCOM", 3, "Installation Task",
	      role=LIAISON, task_type="KTST", documents=[("Signed testing checklist", 0, None)],
	      description="Section office inspects the installation and witnesses the protection tests."),
	_task("MTR", "Meter Purchase", "DISCOM", 3, "Installation Task", role=LIAISON,
	      applicability="Net Meter Purchased Only", task_type="MTR",
	      documents=[("Meter invoice or allocation record", 0, None), ("Meter test certificate", 0, None)],
	      description="Net meter bought from KSEB or a vendor; make and serial recorded."),
	_task("MTRPAY", "Meter Payment", "Internal", 3, "Statutory Fee Payment",
	      applicability="Net Meter Purchased Only", task_type="Net Meter Charge",
	      documents=[("Meter payment receipt", 1, None)],
	      description="Meter charge paid and the cost recorded against the job."),
	_task("BCOM", "Bank Completion Documents", "Bank", 3, "Document Pack", role=DOCS,
	      applicability="Financed Sales Only", task_type="Bank Completion Pack",
	      documents=[("Project completion report (bank)", 1, "BANK-COMPLETION-REPORT"),
	                 ("Bank covering letter - balance transfer", 1, "BANK-COVERING-COMPLETION"),
	                 ("Consumer-vendor agreement", 0, "MNRE-CONSUMER-VENDOR-AGREEMENT"),
	                 ("Completion report data sheet", 0, "COMPLETION-REPORT-DATA"),
	                 ("Geo-tagged photograph collage", 1, None), ("Invoice", 1, None)],
	      description="Completion report, covering letter, agreement and photo collage sent to the "
	                  "lender for the balance."),
	_task("CFILE", "Completion File for Customer", "Internal", 3, "Document Pack", role=DOCS,
	      task_type="Customer Completion File",
	      documents=[("Quotation", 0, None), ("Work orders", 0, None),
	                 ("Customer account statement", 0, "CUSTOMER-STATEMENT"), ("Invoice", 0, None),
	                 ("Company warranty certificate", 1, "WARRANTY-CERTIFICATE"),
	                 ("Manufacturer warranty certificate - modules", 0, None),
	                 ("Manufacturer warranty certificate - inverter", 0, None),
	                 ("Escalation, service and sales contacts", 0, "CUSTOMER-CONTACTS"),
	                 ("Request for refund of registration fee", 0, "KSEB-REFUND-REQUEST")],
	      description="Everything the customer keeps: quotation, work orders, statement, invoice, "
	                  "warranties, contacts and the KSEB refund request."),
	_task("REVIEW", "Customer Review", "Customer", 3, "Customer Review", is_mandatory=0,
	      documents=[("Review photographs and videos", 0, None)],
	      description="The customer's review collected as text, photographs and video."),
	_task("SUBREQ", "Subsidy Request", "Government", 3, "Subsidy Claim", role=DOCS,
	      applicability="Subsidised Only",
	      documents=[("Project completion report (national portal)", 1, "NP-COMPLETION-REPORT"),
	                 ("Portal acknowledgement", 0, None), ("Customer bank confirmation", 0, None)],
	      description="Subsidy claimed on the portal after commissioning."),
	_task("CORR", "Rejection Correction", "Internal", 3, "Subsidy Claim", role=DOCS,
	      is_mandatory=0, applicability="Subsidised Only",
	      documents=[("Correction proof", 0, None)],
	      description="A rejected or queried claim corrected and resubmitted."),
	_task("DBT", "Subsidy Disbursement", "Government", 3, "Subsidy Claim", role=DOCS,
	      applicability="Subsidised Only", documents=[("Subsidy credit confirmation", 1, None)],
	      description="Direct benefit transfer confirmed to the consumer's account."),
]

TASK_CODES = [task["code"] for task in TASKS]

#: Every task up to and including commissioning, in seed order - what a demo job that is
#: "fully commissioned" has done. Tasks a particular job pre-skips simply stay skipped.
CODES_TO_COMMISSIONING = TASK_CODES[: TASK_CODES.index("COMM") + 1]

#: Task codes that share one executing document, keyed by the document that owns them. The
#: engine reads these to know that one Subsidy Claim answers for three task rows.
SHARED_DOCUMENT_CODES = {
	"Subsidy Claim": ("SUBREQ", "CORR", "DBT"),
}


def by_code(code):
	for task in TASKS:
		if task["code"] == code:
			return task
	return None


def checklists():
	"""{code: (name, [(document, mandatory, template_code)])} for every task that produces documents.

	These are expectations for the document register, not gates: the engine no longer
	refuses to complete a task over a missing attachment.
	"""
	return {
		task["code"]: (task["name"], task["documents"])
		for task in TASKS
		if task["documents"]
	}
