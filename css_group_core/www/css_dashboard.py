import frappe


def get_context(context):
	roles = set(frappe.get_roles())
	context.no_cache = 1
	context.full_name = frappe.session.user_fullname or frappe.session.user
	context.roles = sorted(roles)
	context.is_admin = bool(
		{"System Manager", "CSS Core Manager"} & roles
	)
	context.primary_role = (
		"Administrator"
		if context.is_admin
		else next(
			(
				role
				for role in sorted(roles)
				if role.startswith("CSS ")
			),
			"CSS User",
		)
	)
