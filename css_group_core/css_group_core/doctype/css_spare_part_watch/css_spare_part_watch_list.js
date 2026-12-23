frappe.listview_settings["CSS Spare Part Watch"] = {
	onload(listview) {
		listview.page.add_action_item("Draft Material Request", () => {
			const names = listview.get_checked_items().map((d) => d.name);
			if (!names.length) return frappe.msgprint("Tick the parts to order first.");
			frappe.call({
				method: "css_group_core.css_group_core.doctype.css_spare_part_watch.css_spare_part_watch.make_material_request",
				args: { names },
				callback: (r) => frappe.set_route("Form", "Material Request", r.message),
			});
		});
	},
	get_indicator(doc) {
		const c = { OK: "green", "Below Minimum": "orange", "Needed For Service": "orange", "Order Now": "red" };
		return [doc.status, c[doc.status] || "grey", "status,=," + doc.status];
	},
};
