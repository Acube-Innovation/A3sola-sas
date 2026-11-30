# Copyright (c) 2026, Acube Innovations and contributors
# For license information, please see license.txt
"""The pre-installation site photo as the PM Surya Ghar and Jan Samarth portals take it: one
image. The photo itself when the site has one; a collage of them, in a grid, when it has several.

The photos are the ones the job already finds (api/portal_tasks.site_photos): filed on the
customer, the lead, the site survey or the proposal, or the survey's own images.
"""

import io

import frappe
from frappe import _

METHOD = "/api/method/a3_sola.api.site_photo_print.image"
#: Each photo's cell in a collage, in pixels (4:3, as a phone takes them), and the gap between.
CELL_W, CELL_H, GAP = 640, 480, 8
#: One photo on its own is kept up to this size on its longer side.
SINGLE_MAX = 1600


def url(installation, download=False):
	return METHOD + "?installation=" + frappe.utils.quote(installation) + ("&download=1" if download else "")


def prints(installation, count):
	"""View and download, once the site has a photo - "collage" when there are several."""
	what = _("Collage") if count > 1 else _("Photo")
	return [{"label": _("View {0}").format(what), "url": url(installation)},
		{"label": _("Download {0}").format(what), "url": url(installation, download=True)}]


@frappe.whitelist(methods=["GET"])
def image(installation, download=0):
	"""The site photo, or the collage of them, as a JPEG."""
	from a3_sola.api import documents
	from a3_sola.api.portal_tasks import _job, site_photos

	inst = _job(installation, "read")
	urls = [p["url"] for p in site_photos(inst)]
	content = jpeg(urls)
	if not content:
		frappe.throw(_("This project has no pre-installation site photo yet."), frappe.DoesNotExistError)
	frappe.local.response.filename = documents.customer_file_name(
		documents.job_customer(inst), _("Pre-installation site photo"), "jpg")
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	if not frappe.utils.cint(download):
		frappe.local.response.display_content_as = "inline"


def jpeg(urls):
	"""The photos at `urls` as one JPEG - the photo itself, or a collage of several - or None
	when none of them can be read."""
	from PIL import Image, ImageOps

	pictures = []
	for u in urls:
		name = frappe.db.get_value("File", {"file_url": u}, "name")
		if not name:
			continue
		try:
			content = frappe.get_doc("File", name).get_content()
			if content[:5] == b"%PDF-":
				content = _first_page(content)  # a photo scanned or saved as a PDF: its first page
			with Image.open(io.BytesIO(content)) as im:
				pictures.append(ImageOps.exif_transpose(im).convert("RGB"))
		except Exception:
			continue  # not a picture, or damaged
	if not pictures:
		return None
	if len(pictures) == 1:
		out = pictures[0]
		out.thumbnail((SINGLE_MAX, SINGLE_MAX))
	else:
		# Two side by side; three or four in a 2 x 2; five or six in a 3 x 2.
		cols = 2 if len(pictures) <= 4 else 3
		rows = -(-len(pictures) // cols)
		out = Image.new("RGB", (cols * CELL_W + (cols + 1) * GAP, rows * CELL_H + (rows + 1) * GAP), "white")
		for i, pic in enumerate(pictures):
			# The whole photo, never cropped - an upright one sits in the middle of its cell.
			cell = ImageOps.contain(pic, (CELL_W, CELL_H), Image.LANCZOS)
			x = GAP + (i % cols) * (CELL_W + GAP) + (CELL_W - cell.width) // 2
			y = GAP + (i // cols) * (CELL_H + GAP) + (CELL_H - cell.height) // 2
			out.paste(cell, (x, y))
	buffer = io.BytesIO()
	out.save(buffer, format="JPEG", quality=82, optimize=True)
	return buffer.getvalue()


def _first_page(content):
	"""A PDF's first page as a JPEG, by poppler's pdftoppm (installed for the KSEB bill reader)."""
	import os
	import subprocess
	import tempfile

	with tempfile.TemporaryDirectory() as tmp:
		path = os.path.join(tmp, "photo.pdf")
		with open(path, "wb") as f:
			f.write(content)
		subprocess.run(["pdftoppm", "-r", "150", "-jpeg", "-singlefile", "-f", "1", "-l", "1", path,
			os.path.join(tmp, "page")], check=True, timeout=60, capture_output=True)
		with open(os.path.join(tmp, "page.jpg"), "rb") as f:
			return f.read()
