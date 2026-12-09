// Copyright (c) 2026, Acube Innovations and contributors
// For license information, please see license.txt

// One record for every company (patches/v1_3/shared_regulatory_masters): say so, because
// a change here reaches every client's proposals.
frappe.ui.form.on("Statutory Fee Schedule", {
	refresh(frm) {
		frm.set_intro(
			__("<b>Global record:</b> shared by every company. Changes here apply to all clients' proposals."),
			"blue"
		);
	},
});
