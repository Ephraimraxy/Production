frappe.ui.form.on("CSS Policy Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Switch on approval rules"), () => {
			frappe.confirm(
				__("Create the approval rules in this table? From then on these records can only be submitted through an approval request."),
				() => frappe.call({ method: "css_group_core.policy.apply_policy", freeze: true }).then((r) => {
					const d = r.message;
					const lines = [];
					if (d.created.length) lines.push(__("Switched on: {0}", [d.created.join(", ")]));
					if (d.waiting_for_second_manager.length) lines.push(__("Created, waiting for a different manager to activate: {0}", [d.waiting_for_second_manager.map((x) => x.doctype).join(", ")]));
					if (d.already_active.length) lines.push(__("Already in force, left alone: {0}", [d.already_active.join(", ")]));
					frappe.msgprint(lines.join("<br>") || __("Nothing to do."));
					frm.reload_doc();
				})
			);
		}).addClass("btn-primary");
		frappe.call({ method: "css_group_core.policy.get_policy_status" }).then((r) => {
			const rows = r.message || [];
			const html = rows.map((x) => {
				const state = !x.enabled ? __("not included") : x.active_rule ? (x.matches ? __("in force") : __("in force, but different from this table")) : __("not switched on");
				return `<tr><td>${frappe.utils.escape_html(x.reference_doctype)}</td><td>${frappe.utils.escape_html(state)}</td></tr>`;
			}).join("");
			frm.fields_dict.status_html.$wrapper.html(`<table class="table table-bordered"><tr><th>${__("Record")}</th><th>${__("Status")}</th></tr>${html}</table>`);
		});
	},
});
