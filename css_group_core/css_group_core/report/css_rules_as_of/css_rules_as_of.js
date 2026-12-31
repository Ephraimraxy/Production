frappe.query_reports["CSS Rules As Of"] = {
	filters: [
		{ fieldname: "as_of", label: __("As of date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
		{ fieldname: "kind", label: __("Kind"), fieldtype: "Select", options: "\nCSS Machine Capacity Profile\nCSS Loss Tolerance\nCSS Quality Specification\nCSS Production Calendar\nBOM\nCSS Production Shift Pattern\nCSS Downtime Reason\nCSS KPI Definition\nItem\nWorkstation\nWarehouse\nUOM" },
	],
};
