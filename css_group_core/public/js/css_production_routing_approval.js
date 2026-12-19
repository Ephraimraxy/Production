frappe.ui.form.on("CSS Production Routing Approval", {
	refresh(frm) {
		frm.set_query("routing", () => ({
			filters: {
				disabled: 0,
				css_organizational_unit: frm.doc.css_organizational_unit || "",
			},
		}));
		frm.set_intro(
			__(
				"Submit only after verifying the routing against approved factory process evidence. Approval is effective-dated and becomes immutable when submitted."
			)
		);
	},
});
