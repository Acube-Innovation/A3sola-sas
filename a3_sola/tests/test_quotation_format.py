"""Administration > Quotation Format: what is kept, what is refused, and how terms print."""

import io

import frappe
from frappe.tests.utils import FrappeTestCase
from PIL import Image

from a3_sola.api import letterhead
from a3_sola.api import print_cover as pc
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

	def test_another_company_starts_neutral(self):
		other = frappe.db.get_value("Company", {"name": ["!=", frappe.defaults.get_global_default("company")]})
		if not other:
			self.skipTest("one company only")
		self.assertFalse(qf.is_home(other))
		self.assertNotIn("Renewcore", qf.about_us(other, {}) + " ".join(pc.letter_opening(other)))

	def test_numbering_with_parts_off(self):
		self.assertEqual(pc.section_numbers(False)["cost"], "3.3")
		# No company: the built-in About Us, so section 3; the Executive Summary is 3.1.
		draft = {"company": "X", "own": {"show_about": 0, "show_summary": 0, "show_specs": 0}}
		frappe.flags.a3s_quotation_draft = draft
		try:
			out = pc.section_numbers(True, "X")
		finally:
			frappe.flags.a3s_quotation_draft = None
		self.assertEqual((out["main"], out["cost"], out["terms"]), (1, "1.1", "1.2"))

	def test_letterhead_takes_real_images_only(self):
		buffer = io.BytesIO()
		Image.new("RGB", (2, 2)).save(buffer, "PNG")
		self.assertEqual(letterhead.extension(buffer.getvalue()), "png")
		for bad in (b"<svg/>", b"x" * (letterhead.MAX_BYTES + 1)):
			self.assertRaises(frappe.ValidationError, letterhead.extension, bad)

	def test_another_companys_letter_head_is_not_edited(self):
		companies = frappe.get_all("Company", pluck="name", limit=2)
		if len(companies) < 2:
			self.skipTest("one company only")
		mine, theirs = companies
		head = frappe.get_doc({"doctype": "Letter Head", "letter_head_name": "Test Not Mine", "company": theirs,
			"source": "HTML"}).insert(ignore_permissions=True)
		frappe.db.set_value("Company", mine, "default_letter_head", head.name)
		self.assertNotEqual(letterhead._letter_head(mine).name, head.name)
