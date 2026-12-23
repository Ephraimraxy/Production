frappe.ui.form.on("CSS Offline Entry", {
	refresh(frm) {
		if (frm.doc.status !== "Pending Review") return;
		const act = (action) => {
			const run = (note) =>
				frappe.call({
					method: "css_group_core.offline_review.review_offline_entry",
					args: { name: frm.doc.name, action, note },
					callback: () => frm.reload_doc(),
				});
			if (action === "Rejected") {
				frappe.prompt({ fieldname: "note", fieldtype: "Small Text", label: "Reason", reqd: 1 },
					(v) => run(v.note), "Reject entry");
			} else {
				run(frm.doc.review_note);
			}
		};
		frm.add_custom_button("Mark Applied", () => act("Applied"), "Review");
		frm.add_custom_button("Reject", () => act("Rejected"), "Review");
	},
});
