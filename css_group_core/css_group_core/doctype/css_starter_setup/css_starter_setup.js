frappe.ui.form.on("CSS Starter Setup", {
	refresh(frm) {
		frm.set_df_property("help", "options",
			"<p><b>Starter pack.</b> Loads placeholder departments, warehouses, items, recipes, machines and rates, quality limits, loss tolerance, shifts and a safety checklist, so the system works on day one. Every record is named STARTER or says so, and every one can be renamed, edited, cancelled and amended, or deleted at any time.</p>" +
			"<p><b>Load</b> only adds what is missing and never overwrites your edits. <b>Build a practice run</b> makes one run through the real chain (stock, plan, work order, job card) so you can try the phone page and the reports. <b>Remove</b> deletes the starter records nothing uses yet and keeps the rest.</p>");
		frm.add_custom_button(__("Set up everything with proposed defaults"), () => {
			frappe.confirm(__("Load the starter data, the proposed dashboard figures and approval policy, and build a practice run? Nothing is switched on that changes how people work, and nothing you edited is overwritten."), () => {
				frappe.call({
					method: "css_group_core.starter_setup.load_all_defaults",
					args: { company: frm.doc.company || null },
					freeze: true,
					freeze_message: __("Setting everything up..."),
					callback(r) {
						const out = r.message || {};
						frm.set_value("last_result", `Set up: ${out.starter_created} starter records, ${out.kpis_created} dashboard figures, ${out.policy_rows_created} policy rows.`);
						frm.save();
						frappe.msgprint(__("Everything is loaded. Next: review the Approval Policy and press Switch on approval rules. Replace STARTER records with real ones as you get them."));
					},
				});
			});
		}).addClass("btn-primary");
		frm.add_custom_button(__("Load starter data"), () => {
			frappe.call({
				method: "css_group_core.starter_setup.load_starter_data",
				args: { company: frm.doc.company || null },
				freeze: true,
				callback(r) {
					const out = r.message || {};
					frm.set_value("last_result", `Loaded: ${out.created} created, rest already there.`);
					frm.save();
					frappe.msgprint(__("{0} starter records created. Open the workspace to edit them.", [out.created]));
				},
			});
		});
		frm.add_custom_button(__("Build a practice run"), () => {
			frappe.call({
				method: "css_group_core.starter_setup.load_demo_run",
				args: { company: frm.doc.company || null },
				freeze: true,
				freeze_message: __("Building a practice run..."),
				callback(r) {
					const out = r.message || {};
					frm.set_value("last_result", `Practice run ready: plan ${out.plan}, work order ${out.work_order}.`);
					frm.save();
					frappe.msgprint(__("A practice run is ready. Open CSS Manufacturing Run to try downtime, checks and reports on it."));
				},
			});
		});
		frm.add_custom_button(__("Remove unused starter data"), () => {
			frappe.confirm(__("Delete every STARTER record that nothing uses yet? Records already used are kept."), () => {
				frappe.call({
					method: "css_group_core.starter_setup.remove_starter_data",
					freeze: true,
					callback(r) {
						const out = r.message || {};
						frm.set_value("last_result", `Removed ${out.removed}, kept ${out.kept} (in use).`);
						frm.save();
						frappe.msgprint(__("Removed {0}. Kept {1} because they are in use.", [out.removed, out.kept]));
					},
				});
			});
		});
	},
});
