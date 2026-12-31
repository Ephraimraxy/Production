frappe.ui.form.on("CSS Release Readiness", {
	refresh(frm) {
		frm.set_intro(frm.doc.summary || __("Press Refresh to test the lines the system can check."), "blue");
		frm.add_custom_button(__("Refresh automatic checks"), () => {
			frappe.call({ method: "css_group_core.release_readiness.refresh", silent: true }).then(() => frm.reload_doc()).catch(() => {
				frappe.msgprint({ title: __("Could not refresh"), message: __("You may not have permission to update the checklist."), indicator: "orange" });
			});
		}).addClass("btn-primary");
	},
});
