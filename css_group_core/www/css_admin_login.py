import frappe

from css_group_core import help_center

no_cache = 1


def get_context(context):
	"""Administrator sign-in. The list of enrolled people is built here, on the server, and only when the
	person signed in is an administrator. A visitor who has not signed in never sees it."""
	context.no_cache = 1
	context.step = "login"
	context.users = []
	user = frappe.session.user
	if user == "Guest":
		return
	context.csrf_token = frappe.sessions.get_csrf_token()
	if help_center.get_mode(user) == "admin":
		context.step = "choose"
		context.users = help_center.list_enrolled_users()
		context.me = frappe.db.get_value("User", user, "full_name") or user
	else:
		context.step = "denied"
