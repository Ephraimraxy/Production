frappe.query_reports["CSS Organization As Of"] = {
	filters: [
		{ fieldname: "as_of", label: __("As of date"), fieldtype: "Date", reqd: 1, default: frappe.datetime.get_today() },
		{ fieldname: "company", label: __("Company"), fieldtype: "Link", options: "Company" },
	],
};
