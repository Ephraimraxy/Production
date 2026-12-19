frappe.ui.form.on("CSS Machine Capacity Profile", {
	refresh(frm) {
		frm.set_query("workstation", () => ({
			filters: {
				disabled: 0,
				css_organizational_unit: frm.doc.css_organizational_unit || "",
			},
		}));
		frm.set_intro(
			__(
				"Enter output and labour rates only from approved evidence. Submission requires an attached validation source and authorizes this effective-dated profile."
			)
		);
	},
});
