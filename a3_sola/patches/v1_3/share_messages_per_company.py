"""Each company words its own share messages (Administration > Share messages). The built-in
texts now name the sharing company, not Renewcore, and sign off without Renewcore's links -
so Renewcore keeps the signature it sent until now as its own."""

import json

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from a3_sola.api.portal_share import FIELD
from a3_sola.setup.custom_fields_platform import PLATFORM_CUSTOM_FIELDS

RENEWCORE_SIGNATURE = """Best regards,

{sender}
{company}
\U0001F4DE {phone}
Web: \U0001F310 www.renewcoreinnovations.com
- Facebook: https://www.facebook.com/renewcoreinnovations/
- Instagram: https://www.instagram.com/renewcoreinnovations/
- LinkedIn: https://www.linkedin.com/company/renewcore-innovations-llp
- Pinterest: https://www.pinterest.com/renewcoreinnovations/
- X: https://x.com/renewcore
- Tumblr: https://www.tumblr.com/blog/renewcoreinnovations
- Threads: https://www.threads.com/@renewcoreinnovations"""


def execute():
	create_custom_fields({"Company": [f for f in PLATFORM_CUSTOM_FIELDS["Company"] if f["fieldname"] == FIELD]},
		ignore_validate=True)
	for name in frappe.get_all("Company", filters={"company_name": ["like", "Renewcore%"]}, pluck="name"):
		raw = frappe.db.get_value("Company", name, FIELD)
		texts = json.loads(raw) if raw else {}
		if not texts.get("signature"):
			texts["signature"] = RENEWCORE_SIGNATURE
			frappe.db.set_value("Company", name, FIELD, json.dumps(texts, ensure_ascii=False), update_modified=False)
