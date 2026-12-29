frappe.ui.form.on("CSS Attendance Settings", {
	refresh(frm) {
		if (frm.doc.rms_link_enabled && frm.doc.rms_url) {
			frm.add_custom_button(__("Test connection"), () => {
				frappe.call({ method: "css_group_core.attendance_link.test_connection", freeze: true }).then((r) => {
					frappe.show_alert({ message: r.message.message, indicator: r.message.ok ? "green" : "red" }, 10);
					frm.reload_doc();
				});
			});
			frm.add_custom_button(__("Pull attendance now"), () => {
				frappe.call({ method: "css_group_core.attendance_link.pull_attendance", freeze: true, freeze_message: __("Reading from RMS...") }).then((r) => {
					frappe.show_alert({ message: r.message.message, indicator: r.message.ok ? "green" : "red" }, 12);
					frm.reload_doc();
				});
			});
		}
	},
});
