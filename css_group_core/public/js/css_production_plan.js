frappe.ui.form.on("CSS Production Plan", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Build Shift Schedule"), () => {
				frappe.confirm(
					__("Build or replace the shift schedule? Rebuilding resets planner-entered operator availability."),
					() => {
						frappe.call({
							method: "css_group_core.css_group_core.doctype.css_production_plan.css_production_plan.build_shift_schedule",
							args: {
								plan_name: frm.doc.name,
								replace_existing: 1,
							},
							freeze: true,
							freeze_message: __("Building capacity- and material-constrained shift schedule..."),
							callback: () => frm.reload_doc(),
						});
					}
				);
			});
		}

		if (frm.doc.docstatus === 1 && !frm.doc.erpnext_production_plan) {
			frm.add_custom_button(__("Create ERPNext Draft Production Plan"), () => {
				frappe.call({
					method: "css_group_core.css_group_core.doctype.css_production_plan.css_production_plan.create_erpnext_production_plan",
					args: { plan_name: frm.doc.name },
					freeze: true,
					freeze_message: __("Creating a draft ERPNext Production Plan..."),
					callback: () => frm.reload_doc(),
				});
			});
		}

		if (frm.doc.docstatus === 1 && frm.doc.erpnext_production_plan && !frm.doc.erpnext_work_order) {
			frm.add_custom_button(__("Create Draft Work Order"), () => {
				frappe.call({
					method: "css_group_core.css_group_core.doctype.css_production_plan.css_production_plan.create_draft_work_order",
					args: { plan_name: frm.doc.name },
					freeze: true,
					freeze_message: __("Creating a draft ERPNext Work Order..."),
					callback: () => frm.reload_doc(),
				});
			});
		}

		if (frm.doc.docstatus === 1 && frm.doc.erpnext_work_order) {
			frm.add_custom_button(__("Open Work Order"), () => {
				frappe.set_route("Form", "Work Order", frm.doc.erpnext_work_order);
			});
		}

		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("View Plan Variance"), () => {
				frappe.call({
					method: "css_group_core.css_group_core.doctype.css_production_plan.css_production_plan.get_plan_variance",
					args: { plan_name: frm.doc.name },
					callback: (response) => {
						const result = response.message;
						if (!result) return;
						frappe.msgprint({
							title: __("Production Plan Variance"),
							message: [
								__("Status: {0}", [frappe.utils.escape_html(result.status)]),
								__("Requested: {0}", [result.target_qty ?? __("Not available")]),
								__("Scheduled: {0}", [result.scheduled_qty ?? __("Not available")]),
								__("Actual: {0}", [result.actual_qty ?? __("Not yet available")]),
								__("Target variance: {0}", [
									result.target_variance_qty ?? __("Not yet available"),
								]),
							].join("<br>"),
						});
					},
				});
			});
		}
	},
});
