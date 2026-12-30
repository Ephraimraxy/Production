frappe.ui.form.on("CSS Manufacturing Run", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.docstatus !== undefined) {
			frappe.xcall("css_group_core.report_status.get_run_status", { run: frm.doc.name }).then((status) => {
				const colour = { Draft: "gray", Submitted: "blue", "Under review": "orange", Flagged: "red", Approved: "green", Returned: "purple" }[status] || "gray";
				frm.page.set_indicator(__("Report: {0}", [__(status)]), colour);
			}).catch(() => {});
		}
		frm.set_query("stock_entry", "stock_entries", () => ({
			filters: {
				work_order: frm.doc.work_order,
				docstatus: 1,
				purpose: [
					"in",
					[
						"Material Transfer for Manufacture",
						"Material Consumption for Manufacture",
						"Manufacture",
					],
				],
			},
		}));
		frm.set_query("stock_entry_detail", "output_rows", (_doc, cdt, cdn) => {
			const row = locals[cdt][cdn];
			return {
				filters: {
					parent: row.stock_entry || "",
					parenttype: "Stock Entry",
					parentfield: "items",
				},
			};
		});

		if (frm.doc.docstatus === 1 && !frm.doc.reconciliation) {
			frm.add_custom_button(__("Create Draft Reconciliation"), () => {
				frappe.call({
					method: "css_group_core.css_group_core.doctype.css_production_reconciliation.css_production_reconciliation.create_production_reconciliation",
					args: { run_name: frm.doc.name },
					freeze: true,
					freeze_message: __("Calculating material and output variances..."),
					callback: (response) => {
						if (response.message) {
							frappe.set_route(
								"Form",
								"CSS Production Reconciliation",
								response.message
							);
						}
					},
				});
			});
		}

		if (frm.doc.reconciliation) {
			frm.add_custom_button(__("Open Production Reconciliation"), () => {
				frappe.set_route(
					"Form",
					"CSS Production Reconciliation",
					frm.doc.reconciliation
				);
			});
		}
	},
});

frappe.ui.form.on("CSS Manufacturing Run Output", {
	stock_entry_detail(_frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.stock_entry_detail) return;

		frappe.db
			.get_value("Stock Entry Detail", row.stock_entry_detail, [
				"parent",
				"item_code",
				"stock_uom",
				"batch_no",
				"serial_and_batch_bundle",
			])
			.then(({ message }) => {
				if (!message || message.parent !== row.stock_entry) {
					frappe.msgprint(
						__("Select a Stock Entry detail belonging to the selected Stock Entry.")
					);
					frappe.model.set_value(cdt, cdn, "stock_entry_detail", "");
					return;
				}
				frappe.model.set_value(cdt, cdn, {
					item_code: message.item_code,
					stock_uom: message.stock_uom,
					batch_no: message.batch_no,
					serial_and_batch_bundle: message.serial_and_batch_bundle,
				});
			});
	},
});
