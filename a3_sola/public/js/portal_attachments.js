/* Copyright (c) 2026, Acube Innovations and contributors
 * For license information, please see license.txt
 *
 * The Attachments card (templates/includes/portal_attachments.html), a child table of the
 * record's files: each row says what the file is - KSEB Bill, Aadhaar Front, PAN, ... -
 * and can be retyped or removed; new files are uploaded, picked or dropped, as the type
 * chosen above them. All of it goes straight onto the record through
 * a3_sola.api.portal_attachments, and the Snapshot's Attachments count follows.
 */
(function () {
	"use strict";

	var API = "/api/method/a3_sola.api.portal_attachments.";
	var meta = document.querySelector('meta[name="csrf-token"]');
	var csrf = meta ? meta.getAttribute("content") : "";
	var SVG = "http://www.w3.org/2000/svg";

	function message(data, fallback) {
		try {
			var msgs = JSON.parse((data && data._server_messages) || "[]");
			if (msgs.length) return JSON.parse(msgs[0]).message.replace(/<[^>]*>/g, "");
		} catch (e) { /* fall through */ }
		return (data && data.exception ? String(data.exception).split(":").slice(1).join(":").trim() : "") || fallback;
	}

	function size(bytes) {
		if (!bytes) return "";
		if (bytes < 1024) return bytes + " B";
		if (bytes < 1024 * 1024) return Math.round(bytes / 1024) + " KB";
		return (bytes / (1024 * 1024)).toFixed(1) + " MB";
	}

	/* The badge on a row: what kind of file it is, read off its extension. */
	function kind(fileName) {
		var ext = (String(fileName).split(".").pop() || "").toLowerCase();
		if (ext === "pdf") return { label: "PDF", tone: "pdf" };
		if (["png", "jpg", "jpeg", "webp", "gif", "heic", "bmp", "svg"].indexOf(ext) !== -1) return { label: "IMG", tone: "img" };
		if (["doc", "docx", "odt", "rtf", "txt"].indexOf(ext) !== -1) return { label: "DOC", tone: "doc" };
		if (["xls", "xlsx", "ods", "csv"].indexOf(ext) !== -1) return { label: "XLS", tone: "xls" };
		return { label: ext ? ext.slice(0, 4).toUpperCase() : "FILE", tone: "file" };
	}

	function call(method, body, isGet) {
		var opts = { credentials: "same-origin", headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" } };
		var url = API + method;
		if (isGet) url += "?" + new URLSearchParams(body).toString();
		else { opts.method = "POST"; opts.body = body; }
		return fetch(url, opts).then(function (r) {
			return r.json().catch(function () { return {}; }).then(function (data) {
				if (!r.ok) throw new Error(message(data, "Something went wrong (" + r.status + ")."));
				return data.message || {};
			});
		});
	}

	function el(tag, cls, text) {
		var n = document.createElement(tag);
		if (cls) n.className = cls;
		if (text != null) n.textContent = text;
		return n;
	}

	function icon(id) {
		var svg = document.createElementNS(SVG, "svg");
		svg.setAttribute("class", "a3s-ic");
		svg.setAttribute("aria-hidden", "true");
		var use = document.createElementNS(SVG, "use");
		use.setAttribute("href", "#" + id);
		svg.appendChild(use);
		return svg;
	}

	function fillTypes(select, types, value, blank) {
		select.textContent = "";
		var none = el("option", "", blank); none.value = ""; select.appendChild(none);
		types.forEach(function (t) {
			var o = el("option", "", t); o.value = t;
			if (t === value) o.selected = true;
			select.appendChild(o);
		});
	}

	/* Documents read as they are picked, filling the form's fields: {doctype: {type: method}}.
	   The Jan Samarth letter gives the task its reference and approval date. */
	var READERS = {
		"Installation Task": { "Digital Approval Letter": "a3_sola.api.approval_letter.read" },
		"Loan Application": { "Digital Approval Letter": "a3_sola.api.approval_letter.read_for_loan" },
		"Portal Application": { "PM Surya Ghar Acknowledgement": "a3_sola.api.portal_ack.read" }
	};
	var LABELS = { approval_reference: "Jan Samarth Reference", approval_received_on: "Approval Received On",
		application_number: "Application Number", application_date: "Application Date",
		national_portal_application_id: "National Portal Application ID",
		bank_account_holder_name: "Account Holder Name", bank_account_no: "Account Number", bank_name: "Bank",
		bank_branch: "Branch", bank_ifsc_code: "IFSC Code",
		branch_address: "Branch Address", interest_rate: "Interest Rate", tenure_months: "Tenure (months)",
		applied_on: "Applied On", jan_samarth_id: "Jan Samarth ID", status: "Status" };
	/* The document a field is read from, as its note says - "From Aadhaar card" (portal_read_from.js) -
	   and the offer beside a field already holding a value: "Aadhaar card says: …". */
	var SOURCES = { "KSEB Bill": "KSEB bill", "Aadhaar Front": "Aadhaar card", "Aadhaar Back": "Aadhaar card",
		"Bank Proof": "Bank proof", "Bank Passbook": "Bank passbook", "Cancelled Cheque": "Cancelled cheque", "Digital Approval Letter": "Approval letter",
		"PM Surya Ghar Acknowledgement": "Portal acknowledgement" };

	function labelOf(input) {
		var name = input.name || input.id.replace(/^fld-/, "");
		/* A searchable list's label names its search box (portal_combo.js). */
		var label = input.id && (document.querySelector('label[for="' + input.id + '"]') || document.querySelector('label[for="' + input.id + '-search"]'));
		return LABELS[name] || (label ? label.textContent.replace(/\*/g, "").trim() : name.replace(/_/g, " "));
	}

	/* The section a filled field is in opens, so what was filled can be seen. */
	function reveal(input) {
		var panel = input && input.closest(".a3s-wizard__panel");
		var toggle = panel && panel.classList.contains("is-collapsed") && panel.querySelector(".a3s-edit__toggle");
		if (toggle) toggle.click();
	}

	/* A document's fields into the form: on a lead's or customer's form as its KSEB bill's are
	   (portal_kseb_bill.js - a blank filled and marked, a value already there kept, the
	   document's offered beside it); elsewhere, blanks only. Resolves {filled: [labels], offered}. */
	function applyFields(fields, documentType, extras) {
		if (window.a3sReadFill) {
			return window.a3sReadFill(fields, SOURCES[documentType] || documentType, extras).then(function (r) {
				reveal(r.filled[0] || (Object.keys(fields || {}).map(function (n) { return document.getElementById("fld-" + n); }).filter(Boolean)[0]));
				return { filled: r.filled.map(labelOf), replaced: (r.replaced || []).map(labelOf), offered: r.offered };
			});
		}
		return Promise.resolve({ filled: fillFields(fields, SOURCES[documentType] || documentType), offered: 0 });
	}

	/* A field is filled only while blank, or still as this reader last filled it. */
	function fillFields(fields, documentName) {
		var filled = [];
		Object.keys(fields || {}).forEach(function (name) {
			var input = document.getElementById("fld-" + name);
			if (!input || (input.value && input.value !== input.dataset.readFilled)) return;
			input.value = fields[name];
			input.dataset.readFilled = fields[name];
			input.dispatchEvent(new Event("input", { bubbles: true }));
			input.dispatchEvent(new Event("change", { bubbles: true }));
			if (window.a3sReadFrom && documentName) window.a3sReadFrom.mark(input, documentName);
			filled.push((LABELS[name] || name) + " " + fields[name]);
		});
		return filled;
	}

	function offeredNote(n) {
		return n + " field" + (n === 1 ? " already had a value" : "s already had values") +
			": what the document says is shown beside " + (n === 1 ? "it" : "them") + ". Choose Use to take it.";
	}

	Array.prototype.forEach.call(document.querySelectorAll("[data-attach]"), function (card) {
		var doctype = card.dataset.doctype, name = card.dataset.name;
		var list = card.querySelector("[data-attach-list]");
		var table = card.querySelector("[data-attach-table]");
		var empty = card.querySelector("[data-attach-empty]");
		var count = card.querySelector("[data-attach-count]");
		var drop = card.querySelector("[data-attach-new]");
		var hint = card.querySelector("[data-attach-hint]");
		var typeSelect = card.querySelector("[data-attach-type]");
		var input = card.querySelector("[data-attach-input]");
		var button = card.querySelector("[data-attach-upload]");
		var status = card.querySelector("[data-attach-status]");
		var types = [];
		var readable = [];
		/* The customer's files, shown on its other records read-only (api/portal_attachments._inherited). */
		var inherited = [];
		function got(data) {
			if (data && data.inherited) inherited = data.inherited;
			return (data && data.files) || [];
		}
		/* The page's form, which Read fills: none on a view page. */
		/* Asked each time, not once: on a create page the card comes before the form it fills. */
		function hasForm() { return !!document.querySelector("#a3s-record-edit-form, #a3s-record-form, #a3s-lead-edit-form, #a3s-lead-form"); }
		var busy = false;
		/* A record not yet created (data-held): the files picked wait here, as rows, and go up
		   once the form has created it - window.a3sAttachHeld. */
		var held = card.hasAttribute("data-held") ? [] : null;
		/* A create page whose documents fill its form (data-autofill, the customer): a tile per
		   document uploads it as that type, and the form - hidden till now - shows once one is
		   added, or when the person chooses to type the details in. */
		var auto = card.hasAttribute("data-autofill");
		var tiles = card.querySelectorAll("[data-autofill-type]");
		var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

		/* The form, shown - and, asked for, scrolled to with its first field ready to type in. */
		function showForm(go) {
			var f = document.querySelector("[data-autofill-form]");
			if (!f) return;
			var wrap = card.querySelector("[data-autofill-manual-wrap]");
			if (wrap) wrap.hidden = true;
			if (f.hidden) { f.hidden = false; f.classList.add("is-revealed"); }
			if (!go) return;
			f.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
			var first = f.querySelector("input:not([type=hidden]):not([type=file]):not([disabled]), select, textarea");
			if (first) first.focus({ preventScroll: true });
		}

		/* tone: "" for progress, "ok" or "error". */
		function setStatus(text, tone) {
			status.textContent = text || "";
			status.hidden = !text;
			status.dataset.tone = tone || "";
		}

		function form(extra) {
			var body = new FormData();
			body.append("doctype", doctype); body.append("name", name);
			Object.keys(extra || {}).forEach(function (k) { body.append(k, extra[k]); });
			return body;
		}

		function row(f) {
			var tr = el("div", "a3s-attach__row"); tr.setAttribute("role", "row");

			var fileCell = el("span", "a3s-attach__file"); fileCell.setAttribute("role", "cell");
			var k = kind(f.file_name);
			fileCell.appendChild(el("span", "a3s-attach__badge a3s-attach__badge--" + k.tone, k.label));
			var text = el("span", "a3s-attach__text");
			var a = el("a", "a3s-attach__name", f.file_name);
			var openUrl = f.file_url || (f.file && window.URL ? (f.blobUrl = f.blobUrl || URL.createObjectURL(f.file)) : "");
			if (openUrl) { a.href = openUrl; a.target = "_blank"; a.rel = "noopener"; a.title = "Open " + f.file_name; }
			text.appendChild(a);
			text.appendChild(el("span", "a3s-attach__meta", [f.from ? "From " + f.from.toLowerCase() : "", size(f.size), f.by, f.on].filter(Boolean).join(" · ")));
			fileCell.appendChild(text);
			tr.appendChild(fileCell);

			/* A saved file's type is fixed, so it reads as a label. Only a file filed before
			   types existed still has none, and gets one chosen - once. */
			var typeCell = el("span", "a3s-attach__type"); typeCell.setAttribute("role", "cell");
			if (f.document_type) {
				var tag = el("span", "a3s-attach__tag", f.document_type);
				tag.title = "Filed as " + f.document_type;
				typeCell.appendChild(tag);
			} else if (f.can_remove) {
				var pick = el("select", "a3s-attach__select a3s-attach__select--row is-unset");
				pick.setAttribute("aria-label", "Document type of " + f.file_name);
				fillTypes(pick, types, "", "Set document type…");
				pick.addEventListener("change", function () {
					if (!pick.value) return;
					window.a3sConfirm({ title: "File as " + pick.value + "?", text: "File " + f.file_name + " as " + pick.value + "? It cannot be changed afterwards.", ok: "File it" }).then(function (yes) {
						if (!yes) { pick.value = ""; return; }
						setStatus("Saving…");
						call("set_type", form({ file: f.name, document_type: pick.value }))
							.then(function (data) { paint(got(data), true); setStatus(f.file_name + " is filed as " + pick.value + ".", "ok"); })
							.catch(function (e) { pick.value = ""; setStatus(e.message, "error"); });
					});
				});
				typeCell.appendChild(pick);
			} else {
				typeCell.appendChild(el("span", "a3s-attach__tag is-unset", "Not set"));
			}
			tr.appendChild(typeCell);

			var act = el("span", "a3s-attach__act"); act.setAttribute("role", "cell");
			/* Read: the document read by OCR, its details filled into the form - where there is a
			   form to fill: the record's edit or create page. A file waiting for a new record is
			   read from the browser's copy. */
			if (hasForm() && !f.from && f.document_type && readable.indexOf(f.document_type) !== -1) {
				var readBtn = el("button", "a3s-attach__read");
				readBtn.type = "button";
				readBtn.title = "Read " + f.file_name + " and fill the form from it";
				readBtn.setAttribute("aria-label", "Read " + f.file_name);
				readBtn.appendChild(icon("ic-scroll"));
				readBtn.appendChild(el("span", "", "Read"));
				/* Not read yet, where the page is built round reading: the button asks for it. */
				if (auto && f.held && !f.read) readBtn.classList.add("is-cue");
				readBtn.addEventListener("click", function () {
					f.read = true; readBtn.classList.remove("is-cue");
					if (f.held) readPicked(f.file, f.document_type, readBtn);
					else readAgain(f, readBtn);
				});
				act.appendChild(readBtn);
			}
			/* View opens the file in a new tab, as its name does - one not uploaded yet from
			   the browser's own copy of it. */
			var viewUrl = f.file_url || (f.file && window.URL ? (f.blobUrl = f.blobUrl || URL.createObjectURL(f.file)) : "");
			if (viewUrl) {
				var view = el("a", "a3s-attach__remove a3s-attach__view");
				view.href = viewUrl; view.target = "_blank"; view.rel = "noopener";
				view.title = "View " + f.file_name;
				view.setAttribute("aria-label", "View " + f.file_name);
				view.appendChild(icon("ic-eye"));
				act.appendChild(view);
			}
			if (f.file_url) {
				var save = el("a", "a3s-attach__remove a3s-attach__view");
				save.href = f.file_url; save.download = f.file_name || "";
				save.title = "Download " + f.file_name;
				save.setAttribute("aria-label", "Download " + f.file_name);
				save.appendChild(icon("ic-download"));
				act.appendChild(save);
			}
			if (f.held) {
				var drop1 = el("button", "a3s-attach__remove");
				drop1.type = "button"; drop1.title = "Remove " + f.file_name;
				drop1.setAttribute("aria-label", "Remove " + f.file_name);
				drop1.appendChild(icon("ic-trash"));
				drop1.addEventListener("click", function () {
					held.splice(held.indexOf(f), 1);
					paint(held);
				});
				act.appendChild(drop1);
			} else if (f.can_remove) {
				var x = el("button", "a3s-attach__remove");
				x.type = "button"; x.title = "Remove " + f.file_name;
				x.setAttribute("aria-label", "Remove " + f.file_name);
				x.appendChild(icon("ic-trash"));
				x.addEventListener("click", function () {
					window.a3sConfirm({ title: "Remove this file?", text: "Remove " + f.file_name + " from " + name + "?", ok: "Remove", danger: true }).then(function (yes) {
						if (!yes) return;
						setStatus("Removing…");
						call("remove", form({ file: f.name }))
							.then(function (data) { paint(got(data), true); setStatus("Removed " + f.file_name + ".", "ok"); })
							.catch(function (e) { setStatus(e.message, "error"); });
					});
				});
				act.appendChild(x);
			}
			tr.appendChild(act);
			return tr;
		}

		function paint(files, changed) {
			/* The record's own files, then the customer's - not held ones, on a record not made yet. */
			var shown = held ? files : files.concat(inherited);
			list.textContent = "";
			shown.forEach(function (f) { list.appendChild(row(f)); });
			table.hidden = !shown.length;
			/* The tiles say what to upload, so "no files yet" is not said under them. */
			empty.hidden = shown.length > 0 || auto;
			if (count) {
				count.hidden = !shown.length;
				count.textContent = shown.length + " file" + (shown.length === 1 ? "" : "s");
			}
			if (auto) {
				/* Each tile says whether its document is on the card; the first one added shows the form. */
				Array.prototype.forEach.call(tiles, function (tile) {
					var done = files.some(function (f) { return f.document_type === tile.dataset.autofillType; });
					if (tile.classList.contains("is-done") === done) return;
					tile.classList.toggle("is-done", done);
					var cta = tile.querySelector("[data-autofill-cta]");
					cta.textContent = "";
					cta.appendChild(icon(done ? "ic-check" : "ic-upload"));
					cta.appendChild(document.createTextNode(done ? "Added" : "Upload"));
				});
				if (files.length) showForm(false);
			}
			// The Snapshot tile counts the same files.
			Array.prototype.forEach.call(document.querySelectorAll("[data-attachment-count]"), function (n) {
				n.textContent = String(files.length);
			});
			// The KYC Documents card counts the same files (portal_kyc.js).
			if (changed) document.dispatchEvent(new CustomEvent("a3s:attachments-changed", { detail: { doctype: doctype, name: name } }));
		}

		function serverTitle(data) {
			try { return JSON.parse(JSON.parse((data && data._server_messages) || "[]")[0]).title || ""; } catch (e) { return ""; }
		}

		/* A file on the record read again: its fields into the form, to check and save. */
		function readAgain(f, btn, password) {
			return readDoc({ method: "read_file", fileName: f.file_name, documentType: f.document_type, btn: btn,
				body: function (pw) { return form(pw ? { file: f.name, password: pw } : { file: f.name }); } }, password);
		}

		/* A file picked on a record not yet created: read from the browser's copy, nothing kept. */
		function readPicked(file, what, btn) {
			return readDoc({ method: "read_upload", fileName: file.name, documentType: what, btn: btn,
				body: function (pw) {
					var body = form(pw ? { document_type: what, password: pw } : { document_type: what });
					body.append("file", file, file.name);
					return body;
				} });
		}

		/* What a document was read as, into the form, and said. */
		function applyRead(out, fileName, documentType) {
			var warned = out.warnings || [];
			/* A supplier's invoice fills the item rows too: after the rows already entered. */
			var grid = out.rows && document.querySelector("[data-item-table]");
			if (grid) {
				var kept = JSON.parse(grid.querySelector('input[name="__items"]').value || "[]").filter(function (r) { return r.item_code; });
				grid.dispatchEvent(new CustomEvent("a3s:set-rows", { detail: kept.concat(out.rows) }));
				warned = [out.rows.length + " item rows added."].concat(warned);
			}
			return applyFields(out.fields || {}, out.document_type || documentType, out).then(function (res) {
				var parts = [];
				if (res.filled.length) parts.push("Read " + fileName + ": filled " + res.filled.join(", ") + ".");
				/* What the document says comes first: a value typed in before is replaced, and said. */
				if (res.replaced && res.replaced.length) parts.push((res.filled.length ? "Replaced " : "Read " + fileName + ": replaced ") +
					res.replaced.join(", ") + " with what the document says.");
				if (res.offered) parts.push(offeredNote(res.offered));
				if (!parts.length) parts.push("Read " + fileName + ": the form already holds what it says.");
				setStatus(parts.concat(warned).join(" "), warned.length ? "warn" : "ok");
			});
		}

		/* Read a document into the form (api/portal_attachments.read_file / read_upload). */
		function readDoc(job, password) {
			var btn = job.btn;
			if (btn) { btn.disabled = true; btn.classList.add("is-busy"); }
			setStatus("Reading " + job.fileName + "…" + (/\.pdf$/i.test(job.fileName) ? "" : " A photo takes a few seconds."));
			return fetch(API + job.method, {
				method: "POST", credentials: "same-origin",
				headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" },
				body: job.body(password)
			}).then(function (r) {
				return r.json().catch(function () { return {}; }).then(function (data) {
					if (r.ok) return data.message || {};
					/* A locked PDF (an e-Aadhaar): asked for its password, and read again with it. */
					var title = serverTitle(data);
					if (title === "Password Needed" || title === "Wrong Password") {
						var pw = window.prompt(message(data, "This PDF is locked.") + "\n\nAn e-Aadhaar's password is the first 4 letters of the name in CAPITALS and the year of birth, e.g. LIJO1985.");
						if (pw) return readDoc(job, pw).then(function () { return null; });
					}
					throw new Error(message(data, "That did not go through. Try again."));
				});
			}).then(function (out) {
				if (out) return applyRead(out, job.fileName, job.documentType);
			}).catch(function (e) { setStatus(e.message, "error"); }).then(function () {
				if (btn && btn.isConnected) { btn.disabled = false; btn.classList.remove("is-busy"); }
			});
		}

		function needType() {
			if (typeSelect.value) return false;
			setStatus("Choose the document type first.", "error");
			typeSelect.classList.add("is-invalid");
			typeSelect.focus();
			return true;
		}

		/* Read the first file picked, where its type has a reader, into the form's fields. */
		function readInto(file, what) {
			var method = (READERS[doctype] || {})[what];
			if (!method || !file) return;
			var body = new FormData();
			body.append("file", file, file.name);
			/* The job it is for - the new task's, posted with its form - or the task itself,
			   so a letter naming someone else is caught. */
			var source = document.querySelector('#a3s-record-edit-form [name="source"]');
			if (source && source.value) body.append("installation", source.value);
			if (name) body.append("task", name);
			body.append("doctype", doctype);
			if (name) body.append("name", name);
			fetch("/api/method/" + method, {
				method: "POST", credentials: "same-origin",
				headers: { "X-Frappe-CSRF-Token": csrf, Accept: "application/json" }, body: body
			}).then(function (r) { return r.json().catch(function () { return {}; }); }).then(function (data) {
				var fields = (data && data.message && data.message.fields) || {};
				var warned = (data && data.message && data.message.warnings) || [];
				return applyFields(fields, what).then(function (res) {
					/* Said after what the upload said, whichever answered first. */
					var before = status.dataset.tone === "ok" && !status.hidden ? status.textContent + " " : "";
					var said = (res.filled.length ? "Read from the " + what + ": " + res.filled.join(", ") + "." : "") +
						(res.offered ? " " + offeredNote(res.offered) : "");
					/* A letter naming someone other than the job's customer: said, and shown as a warning. */
					if (warned.length) setStatus([(before + said).trim()].concat(warned).join(" ").trim(), "warn");
					else if (said) setStatus((before + said).trim(), "ok");
					else if (!Object.keys(fields).length) setStatus("The " + what + " was kept, but its details could not be read. Use Read to try again, or enter them in the form.", "error");
				});
			}).catch(function () { /* the file is still attached; the fields are typed */ });
		}

		function upload(files) {
			if (!files || !files.length || busy || needType()) return;
			var what = typeSelect.value, last = files[files.length - 1];
			/* Uploaded, not read: each document is read with its Read, one by one. A task's own
			   documents (the approval letter) are still read as they are picked. */
			readInto(last, what);
			var reads = hasForm() && readable.indexOf(what) !== -1;
			var then = reads ? (auto ? " Now press Read on it to fill the form below." : " Choose Read on it to fill the form from it.") : "";
			var body = form({ document_type: what });
			Array.prototype.forEach.call(files, function (file) { body.append("file", file, file.name); });
			var n = files.length;
			var label = n + " file" + (n === 1 ? "" : "s");
			if (held) {
				Array.prototype.forEach.call(files, function (file) {
					held.push({ held: true, file: file, file_name: file.name, size: file.size, document_type: what, by: "Uploads when saved" });
				});
				paint(held);
				setStatus(auto && reads
					? "Added the " + what + ". Now press Read on it to fill the form below - it uploads when you create the record."
					: label + " added as " + what + ". They upload when you save." + then, "ok");
				typeSelect.value = ""; input.value = "";
				return;
			}
			busy = true; button.disabled = true; drop.classList.add("is-busy");
			setStatus("Uploading " + label + " as " + what + "…");
			call("upload", body).then(function (data) {
				paint(got(data), true);
				setStatus("Uploaded " + label + " as " + what + "." + then, "ok");
				typeSelect.value = "";
			}).catch(function (e) { setStatus(e.message, "error"); }).then(function () {
				busy = false; button.disabled = false; drop.classList.remove("is-busy"); input.value = "";
			});
		}

		typeSelect.addEventListener("change", function () {
			typeSelect.classList.remove("is-invalid");
			if (status.dataset.tone === "error" && typeSelect.value) setStatus("");
		});
		button.addEventListener("click", function () { if (!needType()) input.click(); });
		input.addEventListener("change", function () { upload(input.files); });

		/* A tile picks its document - or takes one dropped on it - as its own type. */
		function asType(what) {
			if (types.indexOf(what) === -1) { setStatus("The card is still loading. Try again in a moment.", "error"); return false; }
			typeSelect.value = what; typeSelect.classList.remove("is-invalid");
			return true;
		}
		Array.prototype.forEach.call(tiles, function (tile) {
			var what = tile.dataset.autofillType;
			tile.addEventListener("click", function () { if (!busy && asType(what)) input.click(); });
			["dragenter", "dragover"].forEach(function (ev) {
				tile.addEventListener(ev, function (e) {
					if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") === -1) return;
					e.preventDefault(); tile.classList.add("is-dragging");
				});
			});
			["dragleave", "dragend"].forEach(function (ev) {
				tile.addEventListener(ev, function (e) {
					if (ev === "dragleave" && tile.contains(e.relatedTarget)) return;
					tile.classList.remove("is-dragging");
				});
			});
			tile.addEventListener("drop", function (e) {
				e.preventDefault(); tile.classList.remove("is-dragging");
				if (asType(what)) upload(e.dataTransfer && e.dataTransfer.files);
			});
		});
		var manual = card.querySelector("[data-autofill-manual]");
		if (manual) manual.addEventListener("click", function () { showForm(true); });

		/* Files dropped on the panel upload as the type chosen in it. */
		["dragenter", "dragover"].forEach(function (ev) {
			drop.addEventListener(ev, function (e) {
				if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") === -1) return;
				e.preventDefault(); drop.classList.add("is-dragging");
			});
		});
		["dragleave", "dragend"].forEach(function (ev) {
			drop.addEventListener(ev, function (e) {
				if (ev === "dragleave" && drop.contains(e.relatedTarget)) return;
				drop.classList.remove("is-dragging");
			});
		});
		drop.addEventListener("drop", function (e) {
			e.preventDefault(); drop.classList.remove("is-dragging");
			upload(e.dataTransfer && e.dataTransfer.files);
		});

		/* A file uploaded elsewhere on the page - the KYC Documents card - is listed here too. */
		document.addEventListener("a3s:attachments-reload", function (e) {
			if (!e.detail || e.detail.doctype !== doctype || e.detail.name !== name) return;
			call("list_files", { doctype: doctype, name: name }, true).then(function (data) { paint(got(data)); });
		});

		/* Held files go up to the record the form has just created, a call per type. */
		if (held) window.a3sAttachHeld = function (newName) {
			var byType = {};
			held.forEach(function (f) { (byType[f.document_type] = byType[f.document_type] || []).push(f.file); });
			return Object.keys(byType).reduce(function (chain, what) {
				return chain.then(function () {
					var body = new FormData();
					body.append("doctype", doctype); body.append("name", newName); body.append("document_type", what);
					byType[what].forEach(function (file) { body.append("file", file, file.name); });
					return call("upload", body);
				});
			}, Promise.resolve());
		};
		if (held) window.a3sAttachHeld.count = function () { return held.length; };

		/* A new task's record, opened from the project board: the task's own documents are offered too. */
		var from = new URLSearchParams(window.location.search);
		var heldArgs = { doctype: doctype };
		if (from.get("source_dt") === "Solar Installation" && from.get("source") && from.get("task")) {
			heldArgs.installation = from.get("source"); heldArgs.task = from.get("task");
		}
		(held ? call("held_card", heldArgs, true) : call("list_files", { doctype: doctype, name: name }, true)).then(function (data) {
			types = data.document_types || [];
			readable = data.readable || [];
			fillTypes(typeSelect, types, "", "Document type…");
			if (data.max_file_mb) hint.textContent = auto
				? "PAN or another document: pick its type, then choose or drop the file. Up to " + data.max_file_mb + " MB each."
				: "Pick a document type, then choose or drop files. Up to " + data.max_file_mb + " MB each." +
					(hasForm() && readable.length ? " Then choose Read on each document to fill the form from it." : "");
			paint(got(data));
			drop.hidden = !data.can_upload;
		}).catch(function (e) { setStatus(e.message, "error"); });
	});

	/* The Snapshot's Attachments tile opens this panel: scrolled to, flashed, focused. Bound
	   once, whichever page includes the card. */
	if (!window.a3sAttachJump) {
		window.a3sAttachJump = true;
		document.addEventListener("click", function (e) {
			var tile = e.target.closest && e.target.closest("[data-attach-jump]");
			var panel = tile && document.getElementById("a3s-attachments");
			if (!panel) return;
			e.preventDefault();
			var still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
			panel.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
			panel.focus({ preventScroll: true });
			panel.classList.remove("is-flash");
			void panel.offsetWidth; // restart the flash on a second click
			panel.classList.add("is-flash");
		});
	}
})();
