frappe.ui.form.on("CSS Organizational Unit", {
	setup(frm) {
		frm.set_query("unit_type", () => ({
			filters: { is_active: 1 },
		}));
		frm.set_query("parent_unit", () => ({
			filters: { is_active: 1 },
		}));
	},

	refresh(frm) {
		update_unit_type_requirements(frm);
		if (frm.is_new()) {
			return;
		}

		frm.add_custom_button(__("Preview Change Impact"), () => {
			frappe.call({
				method: "css_group_core.organizational_unit_admin.preview_change_impact",
				args: {
					unit_name: frm.doc.name,
					proposed_parent: frm.doc.parent_unit,
				},
			}).then(({ message }) => {
				if (!message) {
					return;
				}

				const recordSummary = Object.entries(message.scoped_record_counts)
					.map(([doctype, count]) => `${doctype}: ${count}`)
					.join("\n");
				const details = [
					`${__("Units affected")}: ${message.subtree_unit_count}`,
					`${__("Scoped records still linked to these units")}: ${message.scoped_record_total}`,
					`${__("User access assignments in this subtree")}: ${message.user_access_assignments}`,
					`${__("Warehouse sharing grants in this subtree")}: ${message.warehouse_shares}`,
					`${__("Current parent")}: ${message.current_parent || __("None")}`,
					`${__("Proposed parent")}: ${message.proposed_parent_label || __("None")}`,
					"",
					__("Existing operational records are not rewritten; descendant access and reporting scope may change."),
					recordSummary,
				].filter(Boolean);

				frappe.msgprint({
					title: __("Organizational Change Impact"),
					message: `<pre>${frappe.utils.escape_html(details.join("\n"))}</pre>`,
				});
			});
		});
	},

	unit_type(frm) {
		update_unit_type_requirements(frm);
	},
});

function update_unit_type_requirements(frm) {
	if (!frm.doc.unit_type) {
		frm.set_df_property("parent_unit", "reqd", false);
		frm.set_df_property("company", "reqd", false);
		return;
	}

	frappe.db
		.get_value("CSS Organizational Unit Type", frm.doc.unit_type, "is_root_type")
		.then(({ message }) => {
			const isRoot = Boolean(message && message.is_root_type);
			frm.set_df_property("parent_unit", "reqd", !isRoot);
			frm.set_df_property("company", "reqd", !isRoot);
		});
}
