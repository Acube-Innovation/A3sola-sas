// The desk's Item and Product Bundle forms: whose Item this is (api/catalogue.item_owner), as
// a note at the top. An Item has no company of its own; the Company Item list says which
// company's catalogue it is in.
(function () {
	function note(frm, item) {
		if (!item || frm.is_new()) return;
		frappe.call({ method: "a3_sola.api.catalogue.item_owner", args: { item: item } }).then(function (r) {
			var o = r.message;
			if (!o) return;
			var who, colour;
			if (o.system) {
				who = __("<b>System item:</b> used by every company. It cannot be imported or changed by a client.");
				colour = "blue";
			} else if (o.owners.length) {
				who = __("<b>Owned by:</b> ") + o.owners.map(function (x) {
					return frappe.utils.escape_html(x.company) + (x.source ? " (" + frappe.utils.escape_html(x.source) + ")" : "");
				}).join(", ");
				colour = "orange";
			} else {
				who = __("<b>Owned by:</b> {0} (the platform's shared catalogue)", [frappe.utils.escape_html(o.platform || __("the platform"))]);
				colour = "blue";
			}
			if (o.global) who += __(" · <b>Global:</b> offered to every company in the Global Catalogue.");
			frm.set_intro(who, colour);
		});
	}
	frappe.ui.form.on("Item", { refresh: function (frm) { note(frm, frm.doc.name); } });
	frappe.ui.form.on("Product Bundle", { refresh: function (frm) { note(frm, frm.doc.new_item_code); } });
})();
