import frappe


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
