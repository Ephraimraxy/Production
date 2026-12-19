frappe.ui.form.on("Workstation", {
	refresh(frm) {
		frm.set_intro(
			__(
				"Job Capacity is the number of parallel Job Cards, not hourly production throughput. Use an evidence-backed CSS Machine Capacity Profile for approved output rates."
			)
		);
	},
});
