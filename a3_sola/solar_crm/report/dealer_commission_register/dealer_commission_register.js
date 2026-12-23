// Copyright (c) 2026, Acube Innovations and contributors
frappe.query_reports["Dealer Commission Register"] = {
	filters: [
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company", default: frappe.defaults.get_user_default("Company") },
		{ fieldname: "dealer", label: __("Dealer"), fieldtype: "Link", options: "Sales Partner" },
		{ fieldname: "status", label: __("Status"), fieldtype: "Select", options: "\nPending\nAccrued\nReleasable\nReleased\nPaid\nVoid" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date" },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date" },
	],
};
