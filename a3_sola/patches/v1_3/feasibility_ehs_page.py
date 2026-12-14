# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The vendor feasibility report runs on to page 2, the EHS checklist laid out as the client's
"RTS Vendor Feasibility Report PG 2" is - its date, place, signature and seal at that page's
end, none on page 1 - and the EHS Guidance Checklist takes the same layout. For templates
still as seeded; an edited body stays."""

from a3_sola.patches.v1_2.loan_documents_word_format import replace_seeded

#: md5 of each body as last seeded.
SEEDED = {
	"BANK-VENDOR-FEASIBILITY": "0d3358c226024195a6a30755da2f4a2c",
	"BANK-EHS-CHECKLIST": "8750e618877fa11dbe06f9931bd3174e",
}


def execute():
	replace_seeded(SEEDED)
