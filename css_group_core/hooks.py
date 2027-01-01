from css_group_core.permissions import SCOPED_DOCTYPES, SCOPED_QUERY_HOOKS
from css_group_core.approvals import APPROVAL_DOCTYPES

app_name = "css_group_core"
app_title = "CSS Production Suite"
app_publisher = "CSS Group"
app_description = "CSS Group production and operations management"
app_email = "css-core@example.invalid"
app_license = "mit"
app_logo_url = "/assets/css_group_core/images/css-group-logo.png"
app_include_css = [
	"/assets/css_group_core/css/css_group_core.css",
	"/assets/css_group_core/css/help_center.css",
]
app_include_js = [
	"/assets/css_group_core/js/css_branding.js",
	"/assets/css_group_core/js/help_center.js",
	"/assets/css_group_core/js/css_approval.js",
]
boot_session = "css_group_core.help_center.boot_session"
web_include_css = "/assets/css_group_core/css/css_group_core.css"
web_include_js = "/assets/css_group_core/js/login_portal.js"
app_home = "/app/css-operations"

before_install = "css_group_core.install.before_install"
before_migrate = "css_group_core.install.before_migrate"
after_migrate = "css_group_core.install.after_migrate"

permission_query_conditions = {
	"CSS Organizational Unit": "css_group_core.permissions.organization_unit_query",
	**{
		doctype: f"css_group_core.permissions.{hook}"
		for doctype, hook in SCOPED_QUERY_HOOKS.items()
	},
}

has_permission = {
	"CSS Organizational Unit": "css_group_core.permissions.organization_unit_has_permission",
	**{
		doctype: "css_group_core.permissions.scoped_document_has_permission"
		for doctype in SCOPED_DOCTYPES
	},
}

doc_events = {
	doctype: {
		"before_validate": "css_group_core.permissions.inherit_operational_unit",
		"validate": "css_group_core.permissions.validate_operational_document",
	}
	for doctype in SCOPED_DOCTYPES
}
doc_events["Warehouse"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.warehouse_access.validate_warehouse_sharing",
]
doc_events["Asset"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.equipment.validate_asset_register",
]
doc_events["Work Order"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.routing.validate_work_order_routing",
]
doc_events["Job Card"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.routing.validate_job_card_routing",
]
doc_events["Quality Inspection"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.quality.validate_quality_inspection",
]
doc_events["Quality Inspection"]["before_cancel"] = (
	"css_group_core.quality.validate_quality_inspection_cancellation"
)
doc_events["Stock Entry"]["validate"] = [
	"css_group_core.substitution.validate_stock_entry_substitutes",
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.quality.validate_stock_entry_quality_release",
]
doc_events["Purchase Receipt"]["validate"] = [
	"css_group_core.permissions.validate_operational_document",
	"css_group_core.quality.validate_purchase_receipt_quality_release",
]
doc_events["Delivery Note"] = {
	"validate": "css_group_core.quality.validate_delivery_note_quality_release",
}
doc_events["Routing"]["before_save"] = "css_group_core.routing.validate_routing_not_approved"
for doctype in ("Work Order", "Job Card", "Stock Entry"):
	doc_events[doctype]["before_cancel"] = (
		"css_group_core.permissions.validate_manufacturing_source_cancellation"
	)

doctype_js = {
	"CSS Organizational Unit": "public/js/css_organizational_unit.js",
	"CSS Production Plan": "public/js/css_production_plan.js",
	"CSS Manufacturing Run": "public/js/css_manufacturing_run.js",
	"Routing": "public/js/css_routing.js",
	"Workstation": "public/js/css_workstation.js",
	"CSS Machine Capacity Profile": "public/js/css_machine_capacity_profile.js",
	"CSS Production Routing Approval": "public/js/css_production_routing_approval.js",
}

# Apps
# ------------------

# required_apps = []

add_to_apps_screen = [
	{
		"name": "css_group_core",
		"logo": app_logo_url,
		"title": app_title,
		"route": app_home,
		"has_permission": "css_group_core.permissions.has_app_permission",
	}
]

role_home_page = {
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

# The dock, the rail down the left of the desk, is a document rather than a hook. Author it in
# Manage Dock on a developer-mode site and press Export to App, and it is written to
# `css_group_core/dock/css_group_core/css_group_core.json` for git to carry. An app that ships none has no
# rail: its sidebar gets a switcher in the header instead.
#
# A companion app, one that extends a host app rather than standing on its own, says so with
# `mount_on` on that same record, and its entries are appended to the host's rail. Mounting keeps
# the companion off the apps screen, so it takes precedence over any add_to_apps_screen above.

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
# app_include_css = "/assets/css_group_core/css/css_group_core.css"
# app_include_js = "/assets/css_group_core/js/css_group_core.js"

# include js, css files in header of web template
# web_include_css = "/assets/css_group_core/css/css_group_core.css"
# web_include_js = "/assets/css_group_core/js/css_group_core.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "css_group_core/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_kanban_js = {"doctype" : "public/js/doctype_kanban.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "css_group_core/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# automatically load and sync documents of this doctype from downstream apps
# importable_doctypes = [doctype_1]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "css_group_core.utils.jinja_methods",
# 	"filters": "css_group_core.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "css_group_core.install.before_install"
# after_install = "css_group_core.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "css_group_core.uninstall.before_uninstall"
# after_uninstall = "css_group_core.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "css_group_core.utils.before_app_install"
# after_app_install = "css_group_core.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "css_group_core.utils.before_app_uninstall"
# after_app_uninstall = "css_group_core.utils.after_app_uninstall"

# Build
# ------------------
# To hook into the build process

# after_build = "css_group_core.build.after_build"

# To hook into the build process of other apps
# The list of apps being built is passed as an argument

# after_app_build = "css_group_core.build.after_app_build"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "css_group_core.notifications.get_notification_config"

# Awesome Bar
# -----------
# Extra search results: list of dicts with label, description, route, index.
# route: ["List", "ToDo"], "/desk/docs/some/page", or "https://example.com"
# awesomebar_search = ["css_group_core.search.awesomebar_results"]

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
#
# has_permission = {
# 	"Event": "frappe.desk.doctype.event.event.has_permission",
# }

# Document Events
# ---------------
# Hook on document methods and events

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# scheduler_events = {
# 	"all": [
# 		"css_group_core.tasks.all"
# 	],
# 	"daily": [
# 		"css_group_core.tasks.daily"
# 	],
# 	"hourly": [
# 		"css_group_core.tasks.hourly"
# 	],
# 	"weekly": [
# 		"css_group_core.tasks.weekly"
# 	],
# 	"monthly": [
# 		"css_group_core.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "css_group_core.install.before_tests"

# Extend DocType Class
# ------------------------------
#
# Specify custom mixins to extend the standard doctype controller.
# extend_doctype_class = {
# 	"Task": "css_group_core.custom.task.CustomTaskMixin"
# }

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "css_group_core.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "css_group_core.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["css_group_core.utils.before_request"]
# after_request = ["css_group_core.utils.after_request"]

# Job Events
# ----------
# before_job = ["css_group_core.utils.before_job"]
# after_job = ["css_group_core.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"css_group_core.auth.validate"
# ]

# on_social_login = "css_group_core.auth.on_social_login"

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

# Translation
# ------------
# List of apps whose translatable strings should be excluded from this app's translations.
# ignore_translatable_strings_from = []


# Security review additions (appended; see permissions.py)
permission_query_conditions["CSS Offline Entry"] = "css_group_core.permissions.offline_entry_query"
has_permission["CSS Offline Entry"] = "css_group_core.permissions.offline_entry_has_permission"
doc_events["CSS Substitution Approval"] = {"before_submit": "css_group_core.permissions.validate_independent_approval"}
doc_events["CSS Loss Tolerance"] = {"before_submit": "css_group_core.permissions.validate_independent_approval"}

for approval_doctype in APPROVAL_DOCTYPES:
	events = doc_events.setdefault(approval_doctype, {})
	existing = events.get("before_submit")
	enforce_approval = "css_group_core.approvals.enforce_approval_request"
	if not existing:
		events["before_submit"] = enforce_approval
	elif isinstance(existing, str):
		events["before_submit"] = [existing, enforce_approval]
	else:
		events["before_submit"] = [*existing, enforce_approval]

permission_query_conditions["CSS Approval Request"] = (
	"css_group_core.approvals.approval_request_query"
)
has_permission["CSS Approval Request"] = (
	"css_group_core.approvals.approval_request_has_permission"
)
scheduler_events = {
	"hourly": [
		"css_group_core.approvals.escalate_due_approvals",
		"css_group_core.attendance_link.pull_attendance_scheduled",
	],
	"daily": [
		"css_group_core.accounts_setup.roll_fiscal_year",
	],
}

doc_events["CSS Organizational Unit"] = {
	"on_update": "css_group_core.org_history.record_unit_history",
}

for rule_doctype in ("CSS Machine Capacity Profile", "CSS Loss Tolerance", "CSS Quality Specification", "CSS Production Calendar", "BOM"):
	rule_events = doc_events.setdefault(rule_doctype, {})
	for event, handler in (("on_submit", "css_group_core.rule_history.record_in_force"), ("on_cancel", "css_group_core.rule_history.record_withdrawn")):
		existing = rule_events.get(event)
		rule_events[event] = [existing, handler] if isinstance(existing, str) else (existing + [handler] if existing else handler)

for master_doctype in ("CSS Production Shift Pattern", "CSS Downtime Reason", "CSS KPI Definition", "Item", "Workstation", "Warehouse", "UOM"):
	master_events = doc_events.setdefault(master_doctype, {})
	for event, handler in (("on_update", "css_group_core.rule_history.record_change"), ("on_trash", "css_group_core.rule_history.record_deleted")):
		existing = master_events.get(event)
		master_events[event] = [existing, handler] if isinstance(existing, str) else ([*existing, handler] if existing else handler)
