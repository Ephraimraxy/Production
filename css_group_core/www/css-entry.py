import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.throw("Please sign in to enter production figures.", frappe.PermissionError)
	context.no_header = 1
	context.title = "CSS Production Entry"
