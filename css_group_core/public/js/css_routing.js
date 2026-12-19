frappe.ui.form.on("Routing", {
	refresh(frm) {
		const unit = frm.doc.css_organizational_unit;
		frm.set_query("workstation", "operations", (_doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			const filters = {
				disabled: 0,
				css_organizational_unit: unit || "",
			};
			if (row.workstation_type) {
				filters.workstation_type = row.workstation_type;
			}
			return { filters };
		});

		frm.set_intro(
			frm.is_new() || frm.doc.docstatus === 0
				? __(
						"Draft routing data is not production-authorized. Save approved, evidence-backed process details, then submit a CSS Production Routing Approval before using this routing."
					)
				: __("Submitted routing data is controlled by its CSS Production Routing Approval.")
		);
	},

	validate(frm) {
		const populated = (frm.doc.operations || []).filter((row) =>
			[
				row.operation,
				row.workstation_type,
				row.workstation,
			].some((value) => value !== null && value !== undefined && String(value).trim() !== "") ||
			Number(row.time_in_mins) > 0 ||
			Number(row.batch_size) > 0
		);
		const sequences = new Set();

		for (const row of populated) {
			const sequence = Number(row.sequence_id);
			if (
				row.sequence_id === null ||
				row.sequence_id === undefined ||
				row.sequence_id === "" ||
				!Number.isInteger(sequence) ||
				sequence < 0 ||
				sequences.has(sequence)
			) {
				frappe.throw(
					__("Routing steps require unique, non-negative integer sequence numbers.")
				);
			}
			sequences.add(sequence);

			if (!row.operation || !row.workstation) {
				frappe.throw(__("Each populated routing step requires an Operation and Workstation."));
			}
			if (!Number.isFinite(Number(row.time_in_mins)) || Number(row.time_in_mins) <= 0) {
				frappe.throw(__("Each routing step requires a positive operation time."));
			}
			if (!Number.isFinite(Number(row.batch_size)) || Number(row.batch_size) <= 0) {
				frappe.throw(__("Each routing step requires a positive batch size."));
			}
		}
	},
});
