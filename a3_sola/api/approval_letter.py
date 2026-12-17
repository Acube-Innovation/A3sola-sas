# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The Digital Approval Letter from Jan Samarth, read as a KSEB bill is (api/kseb_bill.py): a
PDF from its text, a photo or scan through OCR. Its sanction number is the Jan Samarth task's
reference and its date the day the approval came:

	Digital Sanction for your application : ANS-SOLAR-18883537-6148915
	Date : 28 October 2026

It also gives the lender, the loan's tentative terms and the bank branch, which the Loan Application
takes (loan_values): the lender and branch, the interest rate, the tenure and the branch's address.
"""

import re
from datetime import datetime

import frappe
from frappe import _
from frappe.utils.file_manager import get_max_file_size

from a3_sola.api.kseb_bill import extract_text

DOCUMENT_TYPE = "Digital Approval Letter"
#: The Installation Task fields the letter fills: (field, what is read).
FIELDS = (("approval_reference", "reference"), ("approval_received_on", "date"))


def parse(text):
	"""{reference, date (YYYY-MM-DD)}, as far as the letter's text gives them."""
	text = (text or "").replace("\r", "")
	out = {}
	# Another document picked as the letter (a KSEB bill) gives nothing, not its own dates.
	if not re.search(r"sanction|jan\s*samarth", text, re.IGNORECASE):
		return out
	# The applicant, under the letter's "Congratulations".
	name = re.search(r"Congratulations\s*\n\s*([A-Za-z][A-Za-z .']{1,60}?)\s*\n", text, re.IGNORECASE)
	if name:
		out["name"] = re.sub(r"\s+", " ", name.group(1)).strip()
	reference = re.search(r"Digital\s*Sanction[^:\n]*:\s*([A-Z]{2,}[A-Z0-9]*(?:\s*-\s*[A-Z0-9]+)+)", text, re.IGNORECASE)
	if not reference:
		reference = re.search(r"\b(ANS\s*-\s*[A-Z]+\s*-\s*\d+\s*-\s*\d+)\b", text, re.IGNORECASE)
	if reference:
		out["reference"] = re.sub(r"\s+", "", reference.group(1)).upper()
	date = re.search(r"^\s*Date\s*:?\s*(\d{1,2}\s*[A-Za-z]{3,9}\s*,?\s*\d{4}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4})", text, re.MULTILINE)
	if date:
		out["date"] = _date(date.group(1))
	out.update(_terms(text))
	return {k: v for k, v in out.items() if v}


def _terms(text):
	"""The letter's Loan Details and Bank Branch Details: two columns side by side, each a label
	then its value - "Interest Rate   6.0 %", "Loan Tenure   10 Years", the branch's address
	running on over the lines below its label in the right-hand column."""
	out = {}
	rate = re.search(r"Interest\s*Rate\s*:?\s*(\d{1,2}(?:\.\d+)?)\s*%", text, re.IGNORECASE)
	if rate:
		out["interest_rate"] = float(rate.group(1))
	tenure = re.search(r"(?:Loan\s*)?Tenure\s*:?\s*(\d{1,3})\s*(Years?|Yrs?|Months?)", text, re.IGNORECASE)
	if tenure:
		out["tenure_months"] = int(tenure.group(1)) * (1 if tenure.group(2).lower().startswith("m") else 12)
	amount = re.search(r"Loan\s*Amount\s*:?\s*(?:₹|Rs\.?|INR)?\s*([\d,]{4,})", text, re.IGNORECASE)
	if amount:
		out["loan_amount"] = float(amount.group(1).replace(",", ""))
	lender = re.search(r"digital\s*sanction\s*from\s+([A-Za-z][A-Za-z .&()'-]{2,60}?)\s*$", text, re.IGNORECASE | re.MULTILINE)
	if lender:
		out["lender"] = lender.group(1).strip()
	for key, label in (("branch_name", r"Branch\s*Name"), ("ifsc", r"IFSC\s*Code"), ("bank_code", r"Bank\s*Code")):
		found = re.search(label + r"\s*:?\s*([A-Z0-9][A-Z0-9 .&()-]*?)\s*$", text, re.IGNORECASE | re.MULTILINE)
		if found:
			out[key] = found.group(1).strip()
	out["branch_address"] = _branch_address(text)
	return out


def _branch_address(text):
	"""The branch's address: what follows its label, and what stands in the same column on the
	lines below, up to the next label (Contact Details) or a blank line after it."""
	lines = text.split("\n")
	for i, line in enumerate(lines):
		label = re.search(r"Branch\s*Address\s*:?", line, re.IGNORECASE)
		if not label:
			continue
		column = label.start()
		parts = [line[label.end():].strip()]
		for nxt in lines[i + 1:i + 6]:
			if re.search(r"Contact\s*Details|Processing\s*Fees|Vendor", nxt[column:] if len(nxt) > column else "", re.IGNORECASE):
				break
			piece = nxt[column:].strip() if len(nxt) > column else ""
			if not piece:
				if parts[-1]:
					break
				continue
			parts.append(piece)
		address = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip(" ,")
		return address or None
	return None


def _date(value):
	value = re.sub(r"\s+", " ", value.replace(",", " ")).strip()
	for fmt in ("%d %B %Y", "%d %b %Y", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
		try:
			return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
		except ValueError:
			continue
	return None


def task_values(read):
	"""The task's fields from what the letter gave."""
	return {field: read[key] for field, key in FIELDS if read.get(key)}


#: The Loan Application fields the letter fills: (field, what is read). The letter's date is the
#: day the loan was applied for and approved in principle on Jan Samarth.
LOAN_FIELDS = (("lender", "lender"), ("lender_branch", "branch_name"), ("branch_address", "branch_address"), ("interest_rate", "interest_rate"),
	("tenure_months", "tenure_months"), ("applied_on", "date"), ("jan_samarth_id", "reference"))
#: Where a loan stands once the bank has approved it in principle: with the bank, under review.
LOAN_STATUS = "Under Review"


def loan_values(read):
	"""The Loan Application's fields from what the letter gave - and its status, once it is read."""
	out = {field: read[key] for field, key in LOAN_FIELDS if read.get(key)}
	if read.get("reference"):
		out["status"] = LOAN_STATUS
	return out


def job_letter(installation):
	"""What the job's Digital Approval Letter says, read from the Jan Samarth task's file: {} when
	there is none or it cannot be read. Each file is read once - its reading kept by its URL."""
	from a3_sola.solar_operations.doctype.installation_task.installation_task import approval_letters

	if not installation:
		return {}
	tasks = frappe.get_all("Installation Task", filters={"solar_installation": installation, "task_code": "DAL",
		"docstatus": ["<", 2]}, pluck="name", order_by="modified desc")
	for task in tasks:
		for f in approval_letters(frappe.get_doc("Installation Task", task)):
			found = _read_file(f["file_url"])
			if found.get("reference"):
				return found
	return {}


def _read_file(file_url):
	# v2: the lender and branch are read too; a letter read before is read again.
	key = "a3s_approval_letter::v2::" + (file_url or "")
	cached = frappe.cache.get_value(key)
	if cached is not None:
		return cached
	found = {}
	name = frappe.db.get_value("File", {"file_url": file_url}, "name") if file_url else None
	if name:
		try:
			doc = frappe.get_doc("File", name)
			found, _source = read_content(doc.get_content(), doc.file_name or file_url)
		except Exception:
			found = {}
	frappe.cache.set_value(key, found, expires_in_sec=7 * 24 * 3600)
	return found


def read_content(content, filename):
	text, source = extract_text(content, filename)
	return parse(text), source


def _words(name):
	return [w for w in re.split(r"[^a-z]+", (name or "").lower()) if w]


def same_person(a, b):
	"""Whether two spellings name one person: "Manoj P" and "P MANOJ", "CK Boban" and
	"C.K. Boban". Every full word (three letters or more) of the shorter name is in the other,
	and they share at least one."""
	wa, wb = [w for w in _words(a) if len(w) > 2], [w for w in _words(b) if len(w) > 2]
	if not wa or not wb:
		return True  # nothing to tell them apart by
	short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
	return all(w in long_ for w in short)


def _customer(installation=None, task=None):
	"""The customer's name on the job the letter is for."""
	if task and frappe.db.exists("Installation Task", task):
		installation = frappe.db.get_value("Installation Task", task, "solar_installation")
	if installation and frappe.db.exists("Solar Installation", installation):
		return frappe.db.get_value("Solar Installation", installation, "consumer_name")
	return None


def warnings(found, installation=None, task=None):
	customer = _customer(installation, task)
	if found.get("name") and customer and not same_person(found["name"], customer):
		return [_("This letter is for {0}, but the project is {1}'s. Check it is the right customer's letter.").format(
			found["name"], customer)]
	return []


@frappe.whitelist(methods=["POST"])
def read(installation=None, task=None):
	"""Read the letter posted as `file`: the task's fields to fill, a warning when it names
	someone other than the job's customer, and how it was read. Nothing is saved - the form
	fills its fields, and the file goes on the task as it is attached."""
	if not (frappe.has_permission("Installation Task", "create") or frappe.has_permission("Installation Task", "write")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	upload = (frappe.request.files.getlist("file") or [None])[0] if frappe.request and frappe.request.files else None
	if not upload:
		frappe.throw(_("No file was sent."), frappe.ValidationError)
	content = upload.stream.read()
	if len(content) > get_max_file_size():
		frappe.throw(_("{0} is larger than {1} MB.").format(upload.filename, get_max_file_size() // (1024 * 1024)),
			frappe.ValidationError)
	found, source = read_content(content, upload.filename)
	return {"fields": task_values(found), "name": found.get("name"), "warnings": warnings(found, installation, task),
		"source": source}


@frappe.whitelist(methods=["POST"])
def read_for_loan(installation=None, name=None, **kwargs):
	"""Read the letter posted as `file` into a Loan Application's form: its fields, and a warning
	when it names someone other than the job's customer. Nothing is saved."""
	if not (frappe.has_permission("Loan Application", "create") or frappe.has_permission("Loan Application", "write")):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	upload = (frappe.request.files.getlist("file") or [None])[0] if frappe.request and frappe.request.files else None
	if not upload:
		frappe.throw(_("No file was sent."), frappe.ValidationError)
	content = upload.stream.read()
	if len(content) > get_max_file_size():
		frappe.throw(_("{0} is larger than {1} MB.").format(upload.filename, get_max_file_size() // (1024 * 1024)),
			frappe.ValidationError)
	if not installation and name and frappe.db.exists("Loan Application", name):
		installation = frappe.db.get_value("Loan Application", name, "solar_installation")
	found, source = read_content(content, upload.filename)
	return {"fields": loan_values(found), "name": found.get("name"), "warnings": warnings(found, installation),
		"source": source}


def fill_task(task_name, content, filename):
	"""A letter attached to a saved Jan Samarth task fills its date where it is blank, and its
	reference - the letter's is the official one, so it replaces one typed before it came. The job
	and its loan applications take the reference with it (share_jan_samarth_id)."""
	task = frappe.get_doc("Installation Task", task_name)
	if task.task_code != "DAL" or task.docstatus != 0:
		return {}
	try:
		found, _source = read_content(content, filename)
	except Exception:
		return {}
	return apply_to_task(task, found)


def apply_to_task(task, found):
	"""What the letter gives, onto the Jan Samarth task `task`: its reference always, its date
	where blank; and the reference onto the job and its loans in place of the one it replaces."""
	from a3_sola.solar_operations.doctype.installation_task.installation_task import share_jan_samarth_id

	values = {k: v for k, v in task_values(found).items() if k == "approval_reference" or not task.get(k)}
	values = {k: v for k, v in values.items() if task.get(k) != v}
	if not values:
		return {}
	old = task.get("approval_reference")
	frappe.db.set_value("Installation Task", task.name, values)
	if values.get("approval_reference") and task.solar_installation:
		share_jan_samarth_id(task.solar_installation, values["approval_reference"], replaces=old)
	return values
