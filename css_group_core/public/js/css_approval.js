const cssApprovalDoctypes = [
	"CSS Food Safety Control Point",
	"CSS Loss Tolerance",
	"CSS Machine Capacity Profile",
	"CSS Production Plan",
	"CSS Production Routing Approval",
	"CSS Quality Batch Disposition",
	"CSS Quality Specification",
	"CSS Substitution Approval",
];

cssApprovalDoctypes.forEach((doctype) => {
	frappe.ui.form.on(doctype, {
		refresh(frm) {
			frm.remove_custom_button(__("Request Approval"));
			if (frm.is_new() || frm.doc.docstatus !== 0) return;

			frappe.call({
				method: "css_group_core.approvals.get_approval_options",
				args: { doctype: frm.doctype, name: frm.doc.name },
			}).then((response) => {
				const options = response.message;
				if (!options) return;
				if (options.existing_request && ["Pending", "Escalated"].includes(options.existing_status)) {
					frm.add_custom_button(__("View Approval Request"), () => {
						frappe.set_route("Form", "CSS Approval Request", options.existing_request);
					});
					return;
				}
				if (!options.rule) return;

				frm.add_custom_button(__("Request Approval"), () => {
					if (!options.approvers.length) {
						frappe.msgprint(__("No eligible primary approver is configured for this scope."));
						return;
					}
					if (options.escalation_role && !options.escalation_approvers.length) {
						frappe.msgprint(__("No eligible escalation approver is configured for this scope."));
						return;
					}
					const fields = [
						{
							fieldname: "approver",
							fieldtype: "Select",
							label: __("Approver"),
							options: options.approvers.join("\n"),
							reqd: 1,
						},
					];
					if (options.escalation_role) {
						fields.push({
							fieldname: "escalation_approver",
							fieldtype: "Select",
							label: __("Escalation Approver"),
							options: options.escalation_approvers.join("\n"),
							reqd: 1,
						});
					}

					const dialog = new frappe.ui.Dialog({
						title: __("Request Approval"),
						fields,
						primary_action_label: __("Send Request"),
						primary_action(values) {
							dialog.disable_primary_action();
							frappe.call({
								method: "css_group_core.approvals.request_css_approval",
								args: {
									doctype: frm.doctype,
									name: frm.doc.name,
									approver: values.approver,
									escalation_approver: values.escalation_approver,
								},
								freeze: true,
							}).then((result) => {
								dialog.hide();
								frappe.set_route("Form", "CSS Approval Request", result.message);
							}).finally(() => dialog.enable_primary_action());
						},
					});
					dialog.show();
				});
			});
		},
	});
});

frappe.ui.form.on("CSS Approval Request", {
	refresh(frm) {
		frm.remove_custom_button(__("Approve"));
		frm.remove_custom_button(__("Reject"));
		if (frm.is_new()) return;

		frappe.call({
			method: "css_group_core.approvals.get_approval_request_actions",
			args: { request_name: frm.doc.name },
		}).then((response) => {
			if (!response.message || !response.message.can_decide) return;
			["Approve", "Reject"].forEach((decision) => {
				frm.add_custom_button(__(decision), () => {
					frappe.prompt(
						[
							{
								fieldname: "decision_note",
								fieldtype: "Small Text",
								label: __("Decision reason"),
								reqd: 1,
							},
						],
						(values) => {
							frappe.call({
								method: "css_group_core.approvals.decide_css_approval_request",
								args: {
									request_name: frm.doc.name,
									decision,
									decision_note: values.decision_note,
								},
								freeze: true,
							}).then((result) => {
								frappe.show_alert({
									message: __("Approval request {0}.", [result.message.status.toLowerCase()]),
									indicator: decision === "Approve" ? "green" : "red",
								});
								frm.reload_doc();
							});
						},
						__(decision),
						__(decision)
					);
				});
			});
		});
	},
});
