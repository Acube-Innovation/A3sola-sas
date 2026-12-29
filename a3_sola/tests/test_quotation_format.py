"""Administration > Quotation Format: what is kept, what is refused, and how terms print."""

import frappe
from frappe.tests.utils import FrappeTestCase

from a3_sola.api import quotation_format as qf

BUILTIN = {key: f[3] for key, f in qf.FIELDS.items()}


class TestQuotationFormat(FrappeTestCase):
	def test_only_changes_are_kept(self):
		kept = qf.clean({"heading": "QUOTATION", "validity_days": "30", "extra_warranty": "", "show_terms": 1}, BUILTIN)
		self.assertEqual(kept, {"validity_days": 30})

	def test_refused(self):
		for data in ({"heading": "<script>x</script>"}, {"terms": '<img src="file:///etc/passwd">'},
				{"subject": "{company}"}, {"accent": "red;}"}, {"gap": "999"}, {"about_us": "word " * 1000},
				{"contacts": "a\nb\nc\nd"}):
			self.assertRaises(frappe.ValidationError, qf.clean, data, BUILTIN)

	def test_terms_round_trip(self):
		html = '<ul><li>One</li><li><strong>Delivery:</strong></li></ul><p class="ql-indent-1">a. soon</p>'
		text = qf.html_to_lines(html)
		self.assertEqual(text, "One\nDelivery:\n  a. soon")
		self.assertEqual(qf.lines_to_html(text),
			"<ul><li>One</li><li><strong>Delivery:</strong><ul><li>a. soon</li></ul></li></ul>")

	def test_about_pages(self):
		pages = qf.about_pages("# A\ntext\n---\n# B\n- point")
		self.assertEqual([[k for k, _t in p] for p in pages], [["h2", "p"], ["h2", "li"]])
		self.assertTrue(pages[1][0][1].startswith("2."))

	def test_full_document_sections_fit_a_page(self):
		long_terms = {"terms": "\n".join("Point %d" % i for i in range(60))}
		self.assertTrue(qf.clean(long_terms, BUILTIN, "short"))
		self.assertRaises(frappe.ValidationError, qf.clean, long_terms, BUILTIN, "long")

	def test_untouched_built_ins_are_not_judged(self):
		builtin = dict(BUILTIN, terms="\n".join(["a < b"] * 2000))  # as defaults() returns it
		self.assertEqual(qf.clean({"terms": builtin["terms"]}, builtin, "long"), {})

	def test_own_sections(self):
		kept = qf.clean({"sections": '[{"title": "Notes", "text": "One\\nTwo"}, {"title": "", "text": ""}]'}, BUILTIN)
		self.assertEqual(kept, {"sections": [{"title": "Notes", "text": "One\nTwo"}]})
		self.assertEqual(qf.clean({"sections": "[]"}, BUILTIN), {})
		for bad in ([{"title": "No points"}], [{"title": "<b>", "text": "x"}], [{"title": "t", "text": "x"}] * 9):
			self.assertRaises(frappe.ValidationError, qf.clean, {"sections": bad}, BUILTIN)
