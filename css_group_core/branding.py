import frappe
from frappe import _


ROLE_HOME_PAGES = {
	"System Manager": "/app/css-administration",
	"CSS Core Manager": "/app/css-administration",
	"CSS Core User": "/css-entry",
	"CSS Attendance Feed": "/css-entry",
	"CSS Production Planner": "/css-dashboard",
	"CSS Production Approver": "/css-dashboard",
	"CSS Capacity Approver": "/css-dashboard",
	"CSS Production Executor": "/css-dashboard",
	"CSS Reconciliation Approver": "/css-dashboard",
	"CSS Quality Inspector": "/css-dashboard",
	"CSS Quality Approver": "/css-dashboard",
	"CSS Food Safety Manager": "/css-dashboard",
	"CSS Food Safety User": "/css-dashboard",
	"CSS Maintenance Planner": "/css-dashboard",
	"CSS Maintenance Technician": "/css-dashboard",
	"CSS Safety Officer": "/css-dashboard",
	"CSS Safety Approver": "/css-dashboard",
}


def configure_css_branding():
	frappe.db.set_single_value(
		"Website Settings",
		{
			"app_name": "CSS Production Suite",
			"app_logo": "/assets/css_group_core/images/css-group-logo.png",
			"favicon": "/assets/css_group_core/images/css-group-logo.png",
			"splash_image": "/assets/css_group_core/images/css-group-logo.png",
		},
	)
	frappe.db.set_single_value("System Settings", "app_name", "CSS Production Suite")
	frappe.db.set_single_value(
		"Navbar Settings",
		"app_logo",
		"/assets/css_group_core/images/css-group-logo.png",
	)

	for role_name, home_page in ROLE_HOME_PAGES.items():
		if frappe.db.exists("Role", role_name):
			frappe.db.set_value("Role", role_name, "home_page", home_page)


@frappe.whitelist()
def resolve_css_login(login_type):
	"""Validate which dedicated CSS login a user entered and return its allowed landing page."""
	if frappe.session.user == "Guest":
		frappe.throw(_("Sign in to continue."), frappe.AuthenticationError)

	roles = set(frappe.get_roles())
	is_admin = bool({"System Manager", "CSS Core Manager"} & roles)

	if login_type == "admin":
		if not is_admin:
			frappe.throw(_("This login is reserved for CSS administrators."), frappe.PermissionError)
		return "/app/css-administration"

	if login_type == "user":
		if is_admin:
			return "/app/css-administration"
		if "CSS Core User" in roles or "CSS Attendance Feed" in roles:
			return "/css-entry"
		if roles & {
			"CSS Production Planner",
			"CSS Production Approver",
			"CSS Capacity Approver",
			"CSS Production Executor",
			"CSS Reconciliation Approver",
			"CSS Quality Inspector",
			"CSS Quality Approver",
			"CSS Food Safety Manager",
			"CSS Food Safety User",
			"CSS Maintenance Planner",
			"CSS Maintenance Technician",
			"CSS Safety Officer",
			"CSS Safety Approver",
		}:
			return "/css-dashboard"
		frappe.throw(_("This account has no CSS operational role."), frappe.PermissionError)

	frappe.throw(_("Unknown CSS login type."), frappe.ValidationError)
