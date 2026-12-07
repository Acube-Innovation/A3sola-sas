/*
 * The AI-assisted demo (www/a3sola/ai-demo.html).
 *
 * Six questions, then a walkthrough of a3 sola narrated for the visitor's business. The
 * narration is put together here from their answers: nothing is sent anywhere until they
 * choose "Talk to us", which hands the answers to the demo request form on the homepage
 * (platform.js reads them from sessionStorage).
 *
 * The screens are drawn in HTML in the portal's own look, so they stay crisp and never show
 * a real customer's data.
 */
(function () {
	"use strict";

	var root = document.getElementById("a3s-aid");
	if (!root) return;

	var stage = root.querySelector("[data-stage]");
	var progress = root.querySelector("[data-progress]");
	var talk = root.querySelector("[data-talk]");
	var product = root.dataset.product || "a3 sola";
	var STORE = "a3s-ai-demo";

	function esc(s) {
		return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
			return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
		});
	}

	var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

	/* ------------------------------------------------------------- questions */
	var QUESTIONS = [
		{
			key: "business", text: "What kind of solar business do you run?",
			options: [
				{ v: "home", label: "Residential rooftop EPC", say: "a residential rooftop installer", short: "Residential rooftop EPC" },
				{ v: "ci", label: "Commercial & industrial EPC", say: "a commercial and industrial EPC", short: "C&I EPC" },
				{ v: "dealer", label: "Dealer or channel partner", say: "a solar dealer", short: "Dealer" },
				{ v: "both", label: "Homes and businesses", say: "an installer doing homes and businesses", short: "Residential + C&I" },
			],
		},
		{
			key: "volume", text: "How many installations do you finish in a month?",
			options: [
				{ v: "Under 10", label: "Under 10" },
				{ v: "10-50", label: "10 – 50" },
				{ v: "50-200", label: "50 – 200" },
				{ v: "Over 200", label: "Over 200" },
			],
		},
		{
			key: "subsidy", text: "How much of your work is PM Surya Ghar?",
			options: [
				{ v: "most", label: "Most of it" },
				{ v: "half", label: "About half" },
				{ v: "little", label: "A little" },
				{ v: "none", label: "None" },
			],
		},
		{
			key: "team", text: "How many people are on your team?",
			options: [
				{ v: "1-5", label: "1 – 5" },
				{ v: "6-15", label: "6 – 15" },
				{ v: "16-50", label: "16 – 50" },
				{ v: "50+", label: "More than 50" },
			],
		},
		{
			key: "pain", text: "Where does it hurt most today?",
			options: [
				{ v: "leads", label: "Enquiries slip through" },
				{ v: "proposals", label: "Proposals take too long" },
				{ v: "paperwork", label: "KSEB & subsidy paperwork" },
				{ v: "books", label: "Stock, billing & accounts" },
			],
		},
		{
			key: "today", text: "How do you track projects today?",
			options: [
				{ v: "whatsapp", label: "Excel and WhatsApp" },
				{ v: "paper", label: "Paper and phone calls" },
				{ v: "software", label: "Another software" },
				{ v: "mix", label: "A bit of everything" },
			],
		},
	];

	var answers = {};
	var step = -1; // -1 intro, 0..5 questions, 6 ready, 7 walkthrough

	function option(key) {
		var q = QUESTIONS.filter(function (x) { return x.key === key; })[0];
		return q && q.options.filter(function (o) { return o.v === answers[key]; })[0];
	}

	/* What the answers add up to. */
	function profile() {
		var volume = answers.volume || "10-50";
		var scale = { "Under 10": 1, "10-50": 3, "50-200": 10, "Over 200": 30 }[volume] || 3;
		var big = answers.team === "50+" || volume === "Over 200";
		var plan = big ? "Enterprise" : (answers.team === "1-5" && volume === "Under 10" ? "Starter" : "Growth");
		var biz = option("business") || QUESTIONS[0].options[0];
		return {
			scale: scale,
			big: volume === "50-200" || volume === "Over 200",
			plan: plan,
			planCode: plan.toLowerCase(),
			biz: biz,
			subsidy: answers.subsidy || "half",
			pain: answers.pain || "leads",
			today: answers.today || "mix",
			ci: answers.business === "ci" || answers.business === "both",
			volumeLabel: (option("volume") || { label: "10 – 50" }).label,
			teamLabel: (option("team") || { label: "6 – 15" }).label,
		};
	}

	/* Line icons in the portal's stroke style (templates/includes/portal_icons.html). */
	var ICONS = {
		home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
		lead: '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6M19 8v6M16 11h6"/>',
		pen: '<path d="M4 20h4L20 8l-4-4L4 16z"/><path d="M14 6l4 4"/>',
		check: '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
		board: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/>',
		doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
		wrench: '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18v3h3l6.3-6.3a4 4 0 0 0 5.4-5.4l-2.5 2.5-2.4-.6-.6-2.4z"/>',
		receipt: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6"/>',
		box: '<path d="M21 8l-9-5-9 5v8l9 5 9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/>',
		truck: '<path d="M3 6h11v10H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
		gauge: '<path d="M4 18a8 8 0 1 1 16 0"/><path d="M12 18l4-6"/>',
		ledger: '<path d="M5 4h12a2 2 0 0 1 2 2v14H7a2 2 0 0 1-2-2z"/><path d="M9 8h6M9 12h6"/>',
		alert: '<path d="M12 3l9 16H3z"/><path d="M12 10v4M12 17v.5"/>',
		clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
		cal: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
		wallet: '<path d="M3 7h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H3z"/><path d="M3 7l12-4v4M16 14h2"/>',
	};
	function icon(name) {
		return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[name] || "") + "</svg>";
	}

	function n(x) { return Math.round(x).toLocaleString("en-IN"); }
	function rupees(x) { return "₹" + Math.round(x).toLocaleString("en-IN"); }

	/* ------------------------------------------------------- screen mock-ups */
	function frame(url, nav, active, body) {
		return '<div class="a3s-aid-win">' +
			'<div class="a3s-aid-win__bar"><span class="a3s-dot a3s-dot--red"></span><span class="a3s-dot a3s-dot--amber"></span><span class="a3s-dot a3s-dot--green"></span>' +
			'<span class="a3s-aid-win__url">' + esc(url) + "</span></div>" +
			'<div class="a3s-aid-win__body"><nav class="a3s-aid-win__side" aria-label="Screens in this half">' +
			'<span class="a3s-aid-win__logo">' + esc(product) + "</span>" +
			nav.map(function (s, i) {
				return '<button type="button" class="a3s-aid-win__nav' + (i === active ? " is-active" : "") + '" data-goto="' + i + '">' +
					'<span>' + icon(s.icon) + "</span>" + esc(s.title) + "</button>";
			}).join("") +
			'</nav><div class="a3s-aid-win__main">' + body + "</div></div></div>";
	}

	function head(title, sub, action) {
		return '<div class="a3s-aid-m__head"><div><div class="a3s-aid-m__crumbs">Home / ' + esc(title) + '</div><div class="a3s-aid-m__title">' + esc(title) + "</div>" +
			(sub ? '<div class="a3s-aid-m__sub">' + esc(sub) + "</div>" : "") + "</div>" +
			(action ? '<span class="a3s-aid-m__btn">' + esc(action) + "</span>" : "") + "</div>";
	}

	function badge(text, tone) { return '<span class="a3s-aid-m__badge a3s-aid-m__badge--' + (tone || "neutral") + '">' + esc(text) + "</span>"; }

	function table(cols, rows) {
		return '<div class="a3s-aid-m__card a3s-aid-m__card--flush"><table class="a3s-aid-m__table"><thead><tr>' +
			cols.map(function (c) { return "<th>" + esc(c) + "</th>"; }).join("") + "</tr></thead><tbody>" +
			rows.map(function (r) { return "<tr>" + r.map(function (c) { return "<td>" + c + "</td>"; }).join("") + "</tr>"; }).join("") +
			"</tbody></table></div>";
	}

	function stats(list) {
		return '<div class="a3s-aid-m__stats">' + list.map(function (s) {
			return '<div class="a3s-aid-m__stat"><span class="a3s-aid-m__stat-icon a3s-aid-m__stat-icon--' + s[2] + '">' + icon(s[3]) + '</span><span><span class="a3s-aid-m__stat-label">' +
				esc(s[0]) + '</span><span class="a3s-aid-m__stat-value">' + esc(s[1]) + "</span></span></div>";
		}).join("") + "</div>";
	}

	function rec(name, id) { return '<strong>' + esc(name) + '</strong><span class="a3s-aid-m__meta">' + esc(id) + "</span>"; }

	/* The narration, in sentence groups. A screen's caption is its groups joined; with sound on,
	 * the browser's own voice reads them one sentence at a time.
	 * NARRATION:start */
	var NARRATION = {
		"intro_home": "Right, a residential rooftop installer. Here is A3 Sola, set up the way you would run it.",
		"intro_ci": "Right, a commercial and industrial EPC. Here is A3 Sola, set up the way you would run it.",
		"intro_dealer": "Right, a solar dealer. Here is A3 Sola, set up the way you would run it.",
		"intro_both": "Right, an installer doing homes and businesses. Here is A3 Sola, set up the way you would run it.",
		"dash": "This is where every member of your team starts the day: what is overdue, what is due today and what is coming this week.",
		"dash_whatsapp": "No more scrolling back through the WhatsApp group to find who promised what.",
		"dash_paper": "No more diaries and phone calls to find out what is pending.",
		"dash_software": "Unlike a separate tool, every task here is tied to the customer and the money.",
		"dash_mix": "No more piecing it together from spreadsheets, WhatsApp and memory.",
		"leads": "Every enquiry lands here, whether it came from the website, a WhatsApp message, a walk-in or a QR code at an event.",
		"leads_small": "Each one has an owner and a next follow-up date, so even with a small team, nothing waits on someone remembering.",
		"leads_big": "Each one has an owner and a next follow-up date, so at your volume, nothing waits on someone remembering.",
		"leads_pain": "You said enquiries slip through. This is the screen that stops it.",
		"proposal": "A proposal is built from the customer's bill and roof in a few minutes: system size, generation, cost, payback and the bill of materials, priced from your own catalogue. It goes to the customer as a PDF, or straight to WhatsApp.",
		"proposal_pain": "You said proposals take too long. This is where the hours come back.",
		"subsidy_most": "Since most of your work is PM Surya Ghar, this is the screen your team will live in.",
		"subsidy_half": "With half your work on PM Surya Ghar, this keeps every claim moving.",
		"subsidy_little": "Even for the few PM Surya Ghar jobs you do, nothing is left to memory.",
		"subsidy_none": "You are not on PM Surya Ghar today, but when a customer asks, the checks are already here.",
		"subsidy": "The scheme's slabs are applied for you, every check is recorded, and the subsidy is tracked until it reaches the customer's bank account.",
		"projects_whatsapp": "No more WhatsApp thread for every site.",
		"projects_paper": "No more file folder for every site.",
		"projects": "Every project has one board, from survey to commissioning. Each step has an owner and a due date, and the next step unlocks when the one before is done, so a site never stalls unnoticed.",
		"documents": "Every KSEB and bank document is generated from the one project record, with the right names, numbers and capacities filled in.",
		"documents_pain": "You said the paperwork hurts most. This is where it stops being typed out by hand.",
		"documents_else": "No retyping, and no mismatched consumer numbers.",
		"service": "After commissioning, the five-year service promise is tracked as a list of real visits, not a promise in a drawer. Complaints, AMC visits and warranty claims all stay on the customer's record.",
		"invoices": "This is the ERPNext engine underneath. Invoices carry the right GST split for solar goods and services, and every payment is matched to the project's payment schedule, so you always know who still owes you.",
		"stock": "Panels and inverters are tracked by serial number, from the supplier's bill to the customer's roof, so a warranty claim takes a minute, not a day. Stock reserved for a project cannot be sold twice.",
		"purchases": "Upload a supplier's bill, and the lines are read for you and checked against the purchase order, before anything reaches the books.",
		"profit": "Because sales, stock, purchases and payroll share one set of books, you can see the real margin on every project, not a guess at the end of the year.",
		"profit_pain": "You said stock, billing and accounts hurt most. This is the half that fixes it.",
		"accounts": "Your accountant works from the same data: GST returns, ledgers, profit and loss, and payroll, with no export to another package at the end of the month."
	};
	/* NARRATION:end */

	var PEOPLE = ["Anil Menon", "Priya Varghese", "Joseph Antony", "Sneha Rajan", "Mathew Paul", "Fathima Beevi"];
	var PLACES = ["Ernakulam", "Thrissur", "Aluva", "Kottayam", "Chalakudy", "Kochi"];

	var APP = [
		{
			id: "dashboard", icon: "home", title: "My work", url: "a3solaportal/dashboard",
			draw: function (p) {
				return head("Welcome, Arun", "Here is what you have to do.") +
					stats([["Overdue", n(2 * p.scale), "red", "alert"], ["Due today", n(5 * p.scale), "amber", "clock"], ["Next 7 days", n(14 * p.scale), "sky", "cal"]]) +
					'<div class="a3s-aid-m__cols">' +
					[["Overdue", "red", ["Call back · Priya Varghese", "Upload KSEB feasibility · PRJ-0142"]],
						["Due today", "amber", ["Site survey · Aluva, 5 kW", "Send proposal · Joseph Antony", "Collect advance · PRJ-0139"]],
						["This week", "sky", ["Install · Kottayam, 3 kW", "Net meter request · PRJ-0131", "AMC visit · Kochi"]]].map(function (c) {
						return '<div class="a3s-aid-m__col a3s-aid-m__col--' + c[1] + '"><div class="a3s-aid-m__col-head">' + c[0] + "</div>" +
							c[2].map(function (t) { return '<div class="a3s-aid-m__task">' + esc(t) + "</div>"; }).join("") + "</div>";
					}).join("") + "</div>";
			},
			say: function (p) { return ["dash", "dash_" + p.today]; },
		},
		{
			id: "leads", icon: "lead", title: "Leads", url: "a3solaportal/leads",
			draw: function (p) {
				var stagesList = [["Site Visit Scheduled", "sky"], ["Proposal Sent", "amber"], ["New", "neutral"], ["In Discussion", "sky"], ["Converted", "green"], ["New", "neutral"]];
				return head("Lead", "Prospects and enquiries · " + n(16 * p.scale) + " open", "+ New lead") +
					table(["Lead", "City", "Bill / month", "Stage", "Follow-up"], PEOPLE.map(function (name, i) {
						return [rec(name, "CRM-LEAD-2026-0" + (412 - i * 7)), esc(PLACES[i]), rupees([4500, 8500, 15000, 3200, 9500, 5200][i] * (p.ci ? 4 : 1)),
							badge(stagesList[i][0], stagesList[i][1]), i < 2 ? '<span class="a3s-aid-m__late">Today</span>' : "In " + (i + 1) + " days"];
					}));
			},
			say: function (p) { return ["leads", p.big ? "leads_big" : "leads_small"].concat(p.pain === "leads" ? ["leads_pain"] : []); },
		},
		{
			id: "proposal", icon: "pen", title: "Solar Design Proposal", url: "a3solaportal/solar-design-proposal",
			draw: function (p) {
				var kw = p.ci ? 40 : 5;
				var cost = kw * (p.ci ? 42000 : 58000);
				var gen = kw * 4 * 365;
				return head("Solar Design Proposal", p.ci ? "Athani Industries · 40 kW on-grid" : "Anil Menon · 5 kW on-grid", "Share on WhatsApp") +
					'<div class="a3s-aid-m__tiles">' +
					[["System size", kw + " kW"], ["Yearly generation", n(gen) + " kWh"], ["Project cost", rupees(cost)], ["Payback", p.ci ? "3.4 years" : "4.1 years"]].map(function (t) {
						return '<div class="a3s-aid-m__tile"><span>' + t[0] + "</span><strong>" + t[1] + "</strong></div>";
					}).join("") + "</div>" +
					table(["Item", "Make", "Qty"], [
						["Mono PERC panels, 545 Wp", "Waaree", String(Math.ceil(kw * 1000 / 545))],
						["On-grid inverter", p.ci ? "Sungrow 40 kW" : "Growatt 5 kW", "1"],
						["Mounting structure", "GI, elevated", kw + " kW"],
						["ACDB / DCDB, earthing, cables", "Standard kit", "1"],
					]);
			},
			say: function (p) { return ["proposal"].concat(p.pain === "proposals" ? ["proposal_pain"] : []); },
		},
		{
			id: "subsidy", icon: "check", title: "Subsidy Eligibility", url: "a3solaportal/subsidy-eligibility-check",
			draw: function () {
				return head("Subsidy Eligibility Check", "PM Surya Ghar · Priya Varghese, 3 kW") +
					'<div class="a3s-aid-m__tiles">' +
					[["Category", "Residential"], ["Sanctioned load", "5 kW"], ["Earlier subsidy", "None"], ["Central subsidy", "₹78,000"]].map(function (t) {
						return '<div class="a3s-aid-m__tile"><span>' + t[0] + "</span><strong>" + t[1] + "</strong></div>";
					}).join("") + "</div>" +
					table(["Check", "Result"], [
						["Consumer number matches the KSEB bill", badge("Passed", "green")],
						["Bank account in the consumer's name", badge("Passed", "green")],
						["Portal registration", badge("Done", "green")],
						["Subsidy credited", badge("Waiting", "amber")],
					]);
			},
			say: function (p) { return ["subsidy_" + p.subsidy, "subsidy"]; },
		},
		{
			id: "projects", icon: "board", title: "Projects", url: "a3solaportal/projects",
			draw: function () {
				var colsList = [["Site survey", "done"], ["KSEB feasibility", "done"], ["Installation", "progress"], ["Net meter", "pending"], ["Subsidy claim", "pending"]];
				return head("Project PRJ-0142", "Joseph Antony · 12 kW · Perumbavoor") +
					'<div class="a3s-aid-m__progress"><span style="width:46%"></span></div>' +
					'<div class="a3s-aid-m__board">' + colsList.map(function (c, i) {
						return '<div class="a3s-aid-m__lane"><div class="a3s-aid-m__lane-head">' + esc(c[0]) + "</div>" +
							'<div class="a3s-aid-m__card2 is-' + c[1] + '"><strong>' + ["Roof and load", "Upload feasibility", "Panels and inverter", "Apply to KSEB", "Claim on portal"][i] + "</strong>" +
							'<span>' + { done: "Completed", progress: "In progress", pending: "Pending" }[c[1]] + "</span></div></div>";
					}).join("") + "</div>" +
					'<div class="a3s-aid-m__gap"></div>' +
					table(["Payment schedule", "Amount", "State"], [
						["Advance on order · 40%", rupees(244800), badge("Paid", "green")],
						["On delivery of panels · 50%", rupees(306000), badge("Due 14 Dec", "amber")],
						["After commissioning · 10%", rupees(61200), badge("Not due", "neutral")],
					]);
			},
			say: function (p) { return (p.today === "whatsapp" || p.today === "paper" ? ["projects_" + p.today] : []).concat(["projects"]); },
		},
		{
			id: "documents", icon: "doc", title: "Documents", url: "a3solaportal/projects/documents",
			draw: function () {
				return head("Documents · PRJ-0142", "Generated from the project record", "Download all") +
					table(["Document", "For", "State"], [
						["Feasibility application", "KSEB", badge("Generated", "green")],
						["Work completion report", "KSEB", badge("Generated", "green")],
						["Net meter agreement", "KSEB", badge("Ready to sign", "amber")],
						["Commissioning certificate", "Customer", badge("Waiting", "neutral")],
						["Loan quotation", "Bank", badge("Generated", "green")],
					]);
			},
			say: function (p) { return ["documents", p.pain === "paperwork" ? "documents_pain" : "documents_else"]; },
		},
		{
			id: "service", icon: "wrench", title: "Service & AMC", url: "a3solaportal/service",
			draw: function (p) {
				return head("Service visits", n(6 * p.scale) + " due this month") +
					table(["Customer", "Visit", "Due", "State"], [
						[rec("A V Johnson", "3 kW · installed 2025"), "AMC · year 2", "12 Dec", badge("Scheduled", "sky")],
						[rec("Varghese K D", "5 kW · installed 2024"), "Panel cleaning", "15 Dec", badge("Scheduled", "sky")],
						[rec("Godly Francis", "8 kW · installed 2023"), "Inverter fault", "Today", badge("Open", "red")],
						[rec("Melking Antony", "5 kW · installed 2026"), "First check", "20 Dec", badge("Pending", "amber")],
					]);
			},
			say: function () { return ["service"]; },
		},
	];

	var ENGINE = [
		{
			id: "invoices", icon: "receipt", title: "Invoices & GST", url: "a3solaportal/sales-invoice",
			draw: function (p) {
				return head("Sales Invoice", "Billing with GST · " + n(9 * p.scale) + " this month", "+ New invoice") +
					table(["Invoice", "Customer", "Amount", "Status"], [
						[rec("SINV-2026-00318", "70% solar goods · 30% services"), "Joseph Antony", rupees(612000), badge("Paid", "green")],
						[rec("SINV-2026-00317", "Advance"), "Anil Menon", rupees(95000), badge("Unpaid", "amber")],
						[rec("SINV-2026-00316", "Final"), "Sneha Rajan", rupees(186400), badge("Overdue", "red")],
						[rec("SINV-2026-00315", "AMC"), "A V Johnson", rupees(4720), badge("Paid", "green")],
					]);
			},
			say: function () { return ["invoices"]; },
		},
		{
			id: "stock", icon: "box", title: "Stock & serials", url: "a3solaportal/stock",
			draw: function (p) {
				return head("Stock", "Main store · Ernakulam") +
					table(["Item", "In stock", "Reserved", "Reorder"], [
						["Mono PERC panel 545 Wp", n(120 * p.scale), n(64 * p.scale), badge("OK", "green")],
						["Growatt 5 kW inverter", n(4 * p.scale), n(3 * p.scale), badge("Order now", "red")],
						["GI mounting kit", n(30 * p.scale), n(12 * p.scale), badge("OK", "green")],
						["DC cable 4 sq mm (m)", n(900 * p.scale), n(300 * p.scale), badge("Low", "amber")],
					]);
			},
			say: function () { return ["stock"]; },
		},
		{
			id: "purchases", icon: "truck", title: "Purchases", url: "a3solaportal/purchase-invoice",
			draw: function () {
				return head("Supplier bills", "Read from the PDF, checked against the order", "Upload bill") +
					table(["Bill", "Supplier", "Amount", "Check"], [
						[rec("PINV-2026-00211", "Against PO-00184"), "Waaree Energies", rupees(842000), badge("Matched", "green")],
						[rec("PINV-2026-00210", "Against PO-00181"), "Growatt India", rupees(268500), badge("Matched", "green")],
						[rec("PINV-2026-00209", "No order"), "Local hardware", rupees(18240), badge("Check", "amber")],
					]);
			},
			say: function () { return ["purchases"]; },
		},
		{
			id: "profit", icon: "gauge", title: "Project profit", url: "a3solaportal/reports/project-profit",
			draw: function (p) {
				return head("Profit by project", "This quarter") +
					'<div class="a3s-aid-m__tiles">' +
					[["Revenue", rupees(4200000 * p.scale)], ["Cost", rupees(3150000 * p.scale)], ["Margin", "25%"], ["Projects", n(36 * p.scale)]].map(function (t) {
						return '<div class="a3s-aid-m__tile"><span>' + t[0] + "</span><strong>" + t[1] + "</strong></div>";
					}).join("") + "</div>" +
					'<div class="a3s-aid-m__card"><div class="a3s-aid-m__bars">' +
					[78, 64, 52, 70, 41, 88, 59].map(function (h, i) {
						return '<span style="height:' + h + '%" title="Week ' + (i + 1) + '"></span>';
					}).join("") + "</div></div>";
			},
			say: function (p) { return ["profit"].concat(p.pain === "books" ? ["profit_pain"] : []); },
		},
		{
			id: "accounts", icon: "ledger", title: "Accounts", url: "a3solaportal/accounts",
			draw: function () {
				return head("Accounts", "Ledgers, GST returns and payroll") +
					stats([["Receivable", "₹18.4 L", "amber", "wallet"], ["Payable", "₹9.1 L", "sky", "truck"], ["GST due", "₹2.3 L", "green", "receipt"]]) +
					table(["Report", "Period", ""], [
						["GSTR-1", "November 2026", badge("Ready", "green")],
						["Profit and loss", "This year", badge("Live", "sky")],
						["Payroll", "November 2026", badge("Paid", "green")],
					]);
			},
			say: function () { return ["accounts"]; },
		},
	];

	var HALVES = { app: APP, engine: ENGINE };

	/* The visitor's pain point comes first. */
	function ordered(list, p) {
		var first = { leads: "leads", proposals: "proposal", paperwork: p.subsidy === "none" ? "documents" : "subsidy", books: "profit" }[p.pain];
		var out = list.slice();
		var at = out.findIndex(function (s) { return s.id === first; });
		if (at > 0 && list === APP) {
			var item = out.splice(at, 1)[0];
			out.splice(1, 0, item); // after "My work"
		}
		if (p.subsidy === "none" && list === APP) {
			var sub = out.findIndex(function (s) { return s.id === "subsidy"; });
			if (sub > -1 && sub < out.length - 1) out.push(out.splice(sub, 1)[0]);
		}
		return out;
	}

	/* --------------------------------------------------------------- render */
	function setProgress() {
		if (step < 0 || step > 5) { progress.hidden = true; return; }
		progress.hidden = false;
		progress.innerHTML = QUESTIONS.map(function (q, i) {
			return '<span class="' + (i <= step ? "is-on" : "") + '"></span>';
		}).join("");
	}

	function show(html, focusSel) {
		stopSpeech();
		stage.innerHTML = '<div class="a3s-aid__panel' + (reduceMotion ? "" : " is-entering") + '">' + html + "</div>";
		setProgress();
		root.scrollTop = 0;
		talk.hidden = step < 6;
		var target = stage.querySelector(focusSel || "h1, h2");
		if (target) { target.setAttribute("tabindex", "-1"); target.focus({ preventScroll: true }); }
	}

	function intro() {
		step = -1;
		show('<div class="a3s-aid__center">' +
			'<span class="a3s-aid__eyebrow">Personalised in 30 seconds</span>' +
			"<h1>See " + esc(product) + " built around your solar business</h1>" +
			'<p class="a3s-aid__lead">Six quick questions, then a narrated walkthrough of the real system, set up the way you would run it.</p>' +
			'<button type="button" class="a3s-aid__start" data-start>Start the demo <span aria-hidden="true">→</span></button>' +
			'<p class="a3s-aid__hint">Use ← → keys to navigate · F for full screen · Esc to exit</p></div>');
	}

	function question(i) {
		step = i;
		var q = QUESTIONS[i];
		show('<div class="a3s-aid__center">' +
			'<span class="a3s-aid__eyebrow a3s-aid__eyebrow--sky">Question ' + (i + 1) + " of " + QUESTIONS.length + "</span>" +
			"<h2>" + esc(q.text) + "</h2>" +
			'<div class="a3s-aid__options" role="group" aria-label="' + esc(q.text) + '">' +
			q.options.map(function (o) {
				return '<button type="button" class="a3s-aid__option' + (answers[q.key] === o.v ? " is-picked" : "") + '" data-answer="' + esc(o.v) + '">' + esc(o.label) + "</button>";
			}).join("") + "</div>" +
			'<button type="button" class="a3s-aid__btn a3s-aid__back" data-back>Back</button></div>', ".a3s-aid__option.is-picked, .a3s-aid__option");
	}

	function chips(list) {
		return '<div class="a3s-aid__chips">' + list.map(function (s) { return "<span>" + esc(s.title) + "</span>"; }).join("") + "</div>";
	}

	function ready() {
		step = 6;
		var p = profile();
		var startEngine = p.pain === "books";
		show('<div class="a3s-aid__center a3s-aid__center--wide">' +
			'<span class="a3s-aid__eyebrow">Ready</span>' +
			"<h2>Here is " + esc(product) + " running " + esc(p.biz.say) + "</h2>" +
			'<p class="a3s-aid__lead">Two halves of the same system, sized for ' + esc(p.volumeLabel) + " installations a month and a team of " + esc(p.teamLabel) +
			". We would start you on <strong>" + esc(p.plan) + "</strong>.</p>" +
			'<div class="a3s-aid__halves">' +
			'<button type="button" class="a3s-aid__half' + (startEngine ? "" : " is-suggested") + '" data-half="app"><span class="a3s-aid__half-kicker">The app · ' + APP.length + " screens</span>" +
			"<strong>Sales and projects</strong><span>What your sales team, engineers and installers use every day, on a phone or a laptop.</span>" + chips(ordered(APP, p)) + "</button>" +
			'<button type="button" class="a3s-aid__half' + (startEngine ? " is-suggested" : "") + '" data-half="engine"><span class="a3s-aid__half-kicker">ERPNext engine · ' + ENGINE.length + " screens</span>" +
			"<strong>Stores and accounts</strong><span>The books, stock and GST underneath, so the office never re-enters what the field already did.</span>" + chips(ENGINE) + "</button>" +
			"</div>" +
			'<button type="button" class="a3s-aid__start" data-half="' + (startEngine ? "engine" : "app") + '">Start the walkthrough <span aria-hidden="true">→</span></button>' +
			'<button type="button" class="a3s-aid__btn a3s-aid__back" data-back>Change my answers</button></div>');
	}

	/* ----------------------------------------------------------- walkthrough */
	var tour = { half: "app", list: [], i: 0, playing: false, timer: null, sound: false, started: false };

	/* What the main area of each screen does when clicked. A row or card opens the screen it
	 * leads to (switching halves if it has to); a button shows what it does in the real app. */
	var LINKS = {
		dashboard: { go: [[".a3s-aid-m__task", ["leads", "projects", "projects", "proposal", "invoices", "projects", "documents", "service"]], [".a3s-aid-m__stat", ["leads", "projects", "projects"]]] },
		leads: { go: [["tbody tr", "proposal"]], note: "Opens the new lead form: name, mobile, city and the monthly bill. A lead from the website or a WhatsApp message lands here without typing." },
		proposal: { go: [["tbody tr", "stock"], [".a3s-aid-m__tile", "subsidy"]], note: "Sends the proposal PDF to the customer's WhatsApp in one tap, and records that it was sent." },
		subsidy: { go: [["tbody tr", "documents"], [".a3s-aid-m__tile", "projects"]] },
		projects: { go: [[".a3s-aid-m__card2", ["documents", "documents", "stock", "documents", "subsidy"]], ["tbody tr", "invoices"]] },
		documents: { note: "Downloads every document for the project in one go, filled in from the project record.", rows: "Opens the PDF, generated from the project with the consumer number, capacity and names filled in." },
		service: { rows: "Opens the visit: the checklist, photos from the site and the customer's signature.", go: [[".a3s-aid-m__sub", "projects"]] },
		invoices: { go: [["tbody tr", "profit"]], note: "Opens a new invoice with the GST split for solar goods and services worked out for you." },
		stock: { go: [["tbody tr", "purchases"]] },
		purchases: { go: [["tbody tr", "stock"]], note: "Drop in the supplier's PDF: the lines are read for you and checked against the purchase order." },
		profit: { go: [[".a3s-aid-m__tile", "accounts"], [".a3s-aid-m__bars span", "invoices"]] },
		accounts: { go: [["tbody tr", "invoices"], [".a3s-aid-m__stat", "invoices"]] },
	};

	function titleOf(id) {
		var all = APP.concat(ENGINE).filter(function (x) { return x.id === id; })[0];
		return all ? all.title : "";
	}

	function wireLinks(s) {
		var main = stage.querySelector(".a3s-aid-m");
		if (!main) return;
		var spec = LINKS[s.id] || {};
		(spec.go || []).forEach(function (pair) {
			main.querySelectorAll(pair[0]).forEach(function (el, i) {
				var to = Array.isArray(pair[1]) ? pair[1][i] : pair[1];
				if (!to || to === s.id) return;
				el.dataset.to = to;
				el.setAttribute("role", "button");
				el.setAttribute("tabindex", "0");
				el.setAttribute("title", "Open " + titleOf(to));
			});
		});
		if (spec.rows) {
			main.querySelectorAll("tbody tr").forEach(function (el) {
				if (el.dataset.to) return;
				el.dataset.note = spec.rows;
				el.setAttribute("role", "button");
				el.setAttribute("tabindex", "0");
			});
		}
		var btn = main.querySelector(".a3s-aid-m__btn");
		if (btn && spec.note) {
			btn.dataset.note = spec.note;
			btn.setAttribute("role", "button");
			btn.setAttribute("tabindex", "0");
		}
	}

	function note(text) {
		var win = stage.querySelector(".a3s-aid-win__main");
		if (!win) return;
		var old = win.querySelector(".a3s-aid-win__note");
		if (old) old.remove();
		var el = document.createElement("div");
		el.className = "a3s-aid-win__note";
		el.setAttribute("role", "status");
		el.textContent = text;
		win.appendChild(el);
		setTimeout(function () { el.remove(); }, 4500);
	}

	function goTo(id) {
		tour.playing = false;
		tour.started = true;
		var at = tour.list.findIndex(function (x) { return x.id === id; });
		if (at < 0) {
			var half = tour.half === "app" ? "engine" : "app";
			tour.half = half;
			tour.list = ordered(HALVES[half], profile());
			at = tour.list.findIndex(function (x) { return x.id === id; });
		}
		tour.i = Math.max(0, at);
		renderTour();
	}

	function walkthrough(half) {
		step = 7;
		var p = profile();
		tour.half = half;
		tour.list = ordered(HALVES[half], p);
		tour.i = 0;
		tour.started = false;
		renderTour();
	}

	function renderTour() {
		var p = profile();
		var s = tour.list[tour.i];
		var label = tour.half === "app" ? "sales and projects" : "the ERPNext engine";
		show('<div class="a3s-aid__tour">' +
			'<div class="a3s-aid__tabs" role="tablist" aria-label="Halves of the system">' +
			'<button type="button" role="tab" aria-selected="' + (tour.half === "app") + '" data-half="app">Sales and projects</button>' +
			'<button type="button" role="tab" aria-selected="' + (tour.half === "engine") + '" data-half="engine">ERPNext engine</button></div>' +
			'<div class="a3s-aid__screen-head"><h2>' + esc(s.title) + '</h2><span class="a3s-aid__screen-hint">Click rows, cards and buttons to explore</span><span class="a3s-aid__tag">Product mock-up</span></div>' +
			'<div class="a3s-aid__viewer">' + frame(window.location.host + "/" + s.url, tour.list, tour.i, '<div class="a3s-aid-m">' + s.draw(p) + "</div>") +
			(tour.started ? "" : '<button type="button" class="a3s-aid__play-over" data-play><span class="a3s-aid__play-icon" aria-hidden="true">▶</span>' +
				"<strong>Play the walkthrough</strong><span>" + tour.list.length + " screens in " + esc(label) + " · switch sections any time</span></button>") +
			"</div>" +
			'<div class="a3s-aid__controls">' +
			'<button type="button" class="a3s-aid__play" data-toggle aria-label="' + (tour.playing ? "Pause" : "Play") + '">' + (tour.playing ? "❚❚" : "▶") + "</button>" +
			'<div class="a3s-aid__segments">' + tour.list.map(function (x, i) {
				return '<button type="button" class="' + (i < tour.i ? "is-done" : i === tour.i ? "is-on" : "") + '" data-goto="' + i + '" aria-label="' + esc(x.title) + '"><span></span></button>';
			}).join("") + "</div>" +
			'<span class="a3s-aid__count">' + (tour.i + 1) + "/" + tour.list.length + "</span>" +
			'<button type="button" class="a3s-aid__btn a3s-aid__btn--accent a3s-aid__sound" data-sound aria-pressed="' + tour.sound + '">' +
				(tour.sound ? "🔊 Sound on" : "🔈 Sound off") + "</button>" +
			"</div>" +
			'<p class="a3s-aid__caption">' + esc(captionFor(s, p)) + "</p>" +
			(tour.i === tour.list.length - 1 ? endCard(p) : "") +
			"</div>", ".a3s-aid__screen-head h2");
		wireLinks(s);
		if (tour.playing) schedule(s, p);
	}

	/* The clips for a screen: the opening line on the first screen of the app, then the screen's own. */
	function clipsFor(s, p) {
		var keys = s.say(p);
		if (tour.half === "app" && tour.i === 0) keys = ["intro_" + (answers.business || "home")].concat(keys);
		return keys;
	}

	function captionFor(s, p) {
		return clipsFor(s, p).map(function (k) { return NARRATION[k].replace(/A3 Sola/g, product); }).join(" ");
	}

	function endCard(p) {
		var other = tour.half === "app" ? "engine" : "app";
		return '<div class="a3s-aid__end">' +
			"<div><strong>That is " + (tour.half === "app" ? "the app" : "the engine") + ".</strong> " +
			"Want to see it on your own numbers? We will set up " + esc(p.plan) + " with one of your real projects.</div>" +
			'<div class="a3s-aid__end-actions"><button type="button" class="a3s-aid__btn" data-half="' + other + '">See ' + (other === "app" ? "the app" : "the engine") + "</button>" +
			'<a class="a3s-aid__start a3s-aid__start--sm" href="' + esc(talk.getAttribute("href")) + '" data-talk-link>Talk to us</a></div></div>';
	}

	/* Spoken narration, in the browser's own voice (Web Speech API). It is read one sentence
	 * at a time: Chrome drops long utterances, and a short one recovers if an end event is lost.
	 * A device with no voice installed gets a note and the walkthrough plays silently. */
	var synth = window.speechSynthesis || null;
	var run = 0; // bumped on every stop, so callbacks from an old run do nothing

	function readingTime(text) { return Math.max(2500, text.split(" ").length * 330); }

	function voices() { return synth ? synth.getVoices() : []; }

	function voice() {
		var list = voices().filter(function (v) { return /^en/i.test(v.lang); });
		var pick = function (test) { return list.filter(test)[0]; };
		return pick(function (v) { return /en-IN/i.test(v.lang); }) ||
			pick(function (v) { return /google|natural|online/i.test(v.name) && /en-GB/i.test(v.lang); }) ||
			pick(function (v) { return /google|natural|online/i.test(v.name); }) ||
			pick(function (v) { return /en-GB/i.test(v.lang); }) ||
			list[0] || null;
	}

	/* Voices load late in Chrome: wait up to 1.5 s for them before deciding there are none. */
	function whenVoices(cb) {
		if (!synth) { cb(false); return; }
		if (voices().length) { cb(true); return; }
		var waited = 0;
		var t = setInterval(function () {
			waited += 150;
			if (voices().length || waited >= 1500) { clearInterval(t); cb(voices().length > 0); }
		}, 150);
	}

	function sentences(text) {
		return (text.match(/[^.!?:]+[.!?:]+(\s|$)|[^.!?:]+$/g) || [text]).map(function (x) { return x.trim(); }).filter(Boolean);
	}

	function schedule(s, p) {
		clearTimeout(tour.timer);
		var mine = run;
		var text = captionFor(s, p);
		var advance = function () {
			if (mine !== run || !tour.playing) return;
			if (tour.i < tour.list.length - 1) { tour.i += 1; renderTour(); }
			else { tour.playing = false; renderTour(); }
		};
		var v = tour.sound && voice();
		if (!v) {
			tour.timer = setTimeout(advance, Math.max(6000, readingTime(text)));
			return;
		}
		var parts = sentences(text);
		var k = 0;
		// Chrome can swallow a speak() that follows cancel() at once, so start a moment later.
		tour.timer = setTimeout(function nextPart() {
			if (mine !== run) return;
			if (k >= parts.length) { tour.timer = setTimeout(advance, 700); return; }
			var part = parts[k++];
			var u = new SpeechSynthesisUtterance(part);
			u.voice = v;
			u.lang = v.lang;
			u.rate = 1;
			var done = false;
			var finish = function () {
				if (done || mine !== run) return;
				done = true;
				clearTimeout(guard);
				tour.timer = setTimeout(nextPart, 150);
			};
			// If the end event never comes, carry on after the time the sentence should take.
			var guard = setTimeout(finish, readingTime(part) + 4000);
			u.onend = finish;
			u.onerror = finish;
			synth.speak(u);
		}, 150);
	}

	function stopSpeech() {
		run += 1;
		clearTimeout(tour.timer);
		if (synth) synth.cancel();
	}

	/* -------------------------------------------------------------- "Talk to us" */
	function handOff() {
		var p = profile();
		var parts = QUESTIONS.map(function (q) {
			var o = option(q.key);
			return o ? q.text.replace(/\?$/, "") + ": " + (o.short || o.label) : null;
		}).filter(Boolean);
		try {
			sessionStorage.setItem(STORE, JSON.stringify({
				volume: answers.volume || "",
				plan_code: p.planCode,
				message: "From the AI-assisted demo (suggested plan: " + p.plan + ").\n" + parts.join("\n"),
			}));
		} catch (e) { /* private window: the form still works, just without the answers */ }
	}

	/* ---------------------------------------------------------------- events */
	function close() {
		stopSpeech();
		window.location.href = root.dataset.home || "/";
	}

	function next() {
		if (step === -1) question(0);
		else if (step >= 0 && step < 5 && answers[QUESTIONS[step].key]) question(step + 1);
		else if (step === 5 && answers[QUESTIONS[5].key]) ready();
		else if (step === 6) walkthrough(profile().pain === "books" ? "engine" : "app");
		else if (step === 7 && tour.i < tour.list.length - 1) { tour.i += 1; tour.started = true; renderTour(); }
	}

	function back() {
		if (step === 0) intro();
		else if (step > 0 && step <= 5) question(step - 1);
		else if (step === 6) question(5);
		else if (step === 7) {
			if (tour.i > 0) { tour.i -= 1; renderTour(); } else ready();
		}
	}

	root.addEventListener("click", function (e) {
		var link = e.target.closest("[data-to], [data-note]");
		if (link && root.contains(link)) {
			if (link.dataset.to) goTo(link.dataset.to);
			else {
				tour.playing = false;
				stopSpeech();
				var toggle = root.querySelector("[data-toggle]");
				if (toggle) { toggle.textContent = "▶"; toggle.setAttribute("aria-label", "Play"); }
				note(link.dataset.note);
			}
			return;
		}
		var t = e.target.closest("button, a");
		if (!t || !root.contains(t)) return;
		if (t.matches("[data-close]")) { e.preventDefault(); close(); return; }
		if (t.matches("[data-talk], [data-talk-link]")) { handOff(); stopSpeech(); return; }
		if (t.matches("[data-start]")) { question(0); return; }
		if (t.matches("[data-back]")) { back(); return; }
		if (t.matches("[data-answer]")) {
			answers[QUESTIONS[step].key] = t.dataset.answer;
			t.classList.add("is-picked");
			setTimeout(function () { step < 5 ? question(step + 1) : ready(); }, reduceMotion ? 0 : 180);
			return;
		}
		if (t.matches("[data-half]")) {
			tour.playing = false;
			walkthrough(t.dataset.half);
			return;
		}
		if (t.matches("[data-play]")) { tour.started = true; tour.playing = true; renderTour(); return; }
		if (t.matches("[data-toggle]")) { tour.started = true; tour.playing = !tour.playing; renderTour(); return; }
		if (t.matches("[data-goto]")) { tour.i = Number(t.dataset.goto); tour.started = true; renderTour(); return; }
		if (t.matches("[data-sound]")) {
			if (tour.sound) { tour.sound = false; renderTour(); return; }
			t.disabled = true;
			whenVoices(function (ok) {
				if (!ok) {
					t.disabled = false;
					tour.sound = false;
					note("This browser has no voice installed, so the walkthrough plays without sound. Chrome, Edge or Safari on Windows, Mac, Android or iPhone will read it aloud.");
					return;
				}
				tour.sound = true;
				tour.playing = true;
				tour.started = true;
				renderTour();
			});
		}
	});

	/* ------------------------------------------------------------ full screen */
	var fsButton = root.querySelector("[data-fullscreen]");
	var page = document.documentElement;
	var fsLeftAt = 0; // when full screen last ended, so the Esc that ended it does not also close the demo

	function fsElement() { return document.fullscreenElement || document.webkitFullscreenElement || null; }

	function toggleFullscreen() {
		if (fsElement()) {
			(document.exitFullscreen || document.webkitExitFullscreen).call(document);
		} else {
			var go = page.requestFullscreen || page.webkitRequestFullscreen;
			var r = go && go.call(page);
			if (r && r.catch) r.catch(function () { /* refused, e.g. inside a frame */ });
		}
	}

	function syncFullscreen() {
		var on = !!fsElement();
		if (!on) fsLeftAt = Date.now();
		fsButton.setAttribute("aria-pressed", String(on));
		fsButton.title = on ? "Exit full screen (F)" : "Full screen (F)";
		fsButton.querySelector(".a3s-aid__fs-word").textContent = on ? "Exit full screen" : "Full screen";
		fsButton.querySelector("[data-enter]").toggleAttribute("hidden", on);
		fsButton.querySelector("[data-exit]").toggleAttribute("hidden", !on);
	}

	if (fsButton && (document.fullscreenEnabled || document.webkitFullscreenEnabled)) {
		fsButton.hidden = false;
		fsButton.addEventListener("click", toggleFullscreen);
		document.addEventListener("fullscreenchange", syncFullscreen);
		document.addEventListener("webkitfullscreenchange", syncFullscreen);
	}

	document.addEventListener("keydown", function (e) {
		if (e.target.closest && e.target.closest("input, textarea, select")) return;
		var link = e.target.closest && e.target.closest("[data-to], [data-note]");
		if (link && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); link.click(); return; }
		if (e.key === "Escape") {
			// Esc first leaves full screen; only an Esc after that closes the demo.
			if (fsElement() || Date.now() - fsLeftAt < 400) return;
			close();
		} else if ((e.key === "f" || e.key === "F") && !e.ctrlKey && !e.metaKey && !e.altKey && fsButton && !fsButton.hidden) toggleFullscreen();
		else if (e.key === "ArrowRight") next();
		else if (e.key === "ArrowLeft") back();
	});

	if (synth) voices(); // ask early, so the list is ready by the time Sound on is pressed
	window.addEventListener("pagehide", stopSpeech);

	document.documentElement.classList.add("a3s-aid-open");
	intro();
})();
