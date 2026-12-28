import os
import re
import unittest

APP = os.path.dirname(os.path.abspath(__file__))


def _read(*parts):
	with open(os.path.join(APP, *parts), encoding="utf-8") as f:
		return f.read()


def _block(css, selector_start):
	"""Return the body of the first rule whose selector list starts with selector_start."""
	m = re.search(re.escape(selector_start) + r"[^{]*\{(.*?)\}", css, re.S)
	return m.group(1) if m else ""


class TestBranding(unittest.TestCase):
	def test_separate_admin_and_user_login_routes_exist(self):
		admin = _read("www", "css-admin-login.html")
		user = _read("www", "css-user-login.html")
		css = _read("public", "css", "css-login.css")
		js = _read("public", "js", "css-login.js")
		self.assertNotIn("CSS administrator login", user)
		self.assertIn("css-admin-login", admin)
		for needle in ("CSS Administrator", "Sign in as administrator", "/css-user-login"):
			self.assertIn(needle, admin)
		for needle in ("CSS User", "Log In"):
			self.assertIn(needle, user)
		for needle in ("@media (max-width: 760px)", ".login-shell", ".login-card"):
			self.assertIn(needle, css)
		for needle in ("css-admin-login", "resolve_css_login", "/api/method/login"):
			self.assertIn(needle, js)

	def test_role_landing_pages_and_suite_branding_are_configured(self):
		hooks = _read("hooks.py")
		for needle in (
			'role_home_page',
			'"System Manager": "/app/css-administration"',
			'"CSS Core Manager": "/app/css-administration"',
			'"CSS Core User": "/css-entry"',
			'"CSS Production Planner": "/css-dashboard"',
		):
			self.assertIn(needle, hooks)

		branding = _read("branding.py")
		for needle in (
			"CSS Production Suite",
			'"app_logo": "/assets/css_group_core/images/css-group-logo.png"',
			'"favicon": "/assets/css_group_core/images/css-group-logo.png"',
			'"splash_image": "/assets/css_group_core/images/css-group-logo.png"',
		):
			self.assertIn(needle, branding)

	def test_branding_script_masks_framework_and_erpnext_for_regular_users(self):
		js = _read("public", "js", "css_branding.js")
		for needle in (
			"CSS ERP Suite",
			"CSS_LOGO",
			"isAdmin",
			"isSystemManager",
			"card.style.display",
		):
			self.assertIn(needle, js)

	def test_responsive_role_dashboard_and_offline_shell_exist(self):
		html = _read("www", "css-dashboard.html")
		css = _read("public", "css", "dashboard.css")
		js = _read("public", "js", "dashboard.js")
		sw = _read("www", "css-dashboard-sw.js")
		for needle in ("viewport-fit=cover", "CSS Production Suite", "roleCards", "offline-link"):
			self.assertIn(needle, html)
		for needle in ("@media (max-width: 800px)", "@media (max-width: 540px)", ".quick-grid"):
			self.assertIn(needle, css)
		for needle in ("navigator.onLine", "applyCards", "CSS Core User"):
			self.assertIn(needle, js)
		for needle in ("css-dashboard-v1", "css-dashboard", "caches.open"):
			self.assertIn(needle, sw)

	def test_brand_variables_light_and_dark(self):
		css = _read("public", "css", "css_group_core.css")
		light = _block(css, ":root")
		dark = _block(css, '[data-theme="dark"]')
		for var in ("--css-brand-primary", "--css-brand-accent", "--css-brand-background", "--css-brand-foreground"):
			self.assertIn(var + ":", light, var + " missing in light theme")
		self.assertIn("--css-brand-primary: #14357a", light)
		self.assertIn("--css-brand-accent: #f97316", light)
		self.assertIn("--css-brand-primary: #7aa2e8", dark)
		self.assertIn("--css-brand-background:", dark)
		self.assertIn("--css-brand-foreground:", dark)

	def test_login_page_is_styled(self):
		css = _read("public", "css", "css_group_core.css")
		self.assertIn(".page-card-head::before", css)
		self.assertIn("css-login-panel", css)  # blue panel on the left carries the logo
		self.assertIn("css-group-logo-white.png", _read("public", "js", "login_portal.js"))
		self.assertNotIn("#206e33", css)  # the green belongs to the other site

	def test_logo_has_no_white_plate_in_login_or_dashboard(self):
		login_css = _read("public", "css", "css-login.css")
		dashboard_css = _read("public", "css", "dashboard.css")
		global_css = _read("public", "css", "css_group_core.css")
		self.assertIn(".brand-logo {\n", login_css)
		self.assertIn("background: transparent;", login_css)
		self.assertIn("padding: 0;", login_css)
		self.assertIn(".brand img {\n", dashboard_css)
		self.assertIn("background: transparent;", dashboard_css)
		self.assertIn(".body-sidebar .sidebar-header .app-logo,", global_css)
		self.assertIn("background: transparent;", global_css)
		self.assertIn("@keyframes css-logo-pulse", global_css)
		self.assertIn("body .es-spinner", global_css)
		self.assertIn("css-group-logo.png", global_css)

	def test_entry_page_assets_exist(self):
		html = _read("www", "css-entry.html")
		paths = re.findall(r'(?:href|src)="(/assets/css_group_core/[^"]+)"', html)
		self.assertTrue(paths)
		for p in paths:
			rel = p.replace("/assets/css_group_core/", "", 1)
			self.assertTrue(os.path.exists(os.path.join(APP, "public", *rel.split("/"))), p + " not found")
		sw = _read("www", "css-entry-sw.js")
		for p in re.findall(r'"(/assets/css_group_core/[^"]+)"', sw):
			rel = p.replace("/assets/css_group_core/", "", 1)
			self.assertTrue(os.path.exists(os.path.join(APP, "public", *rel.split("/"))), p + " not found")

	def test_entry_js_uses_only_existing_element_ids(self):
		html_ids = set(re.findall(r'\bid="([^"]+)"', _read("www", "css-entry.html")))
		js = _read("public", "js", "entry.js")
		used = set(re.findall(r'\$\("([^"]+)"\)', js)) | set(re.findall(r'getElementById\("([^"]+)"\)', js))
		self.assertTrue(used)
		self.assertEqual(sorted(used - html_ids), [], "entry.js refers to ids not in the page")

	def test_entry_html_has_signin_and_main(self):
		html = _read("www", "css-entry.html")
		self.assertRegex(html, r'<p id="signin"[^>]*>')
		self.assertIn("sign in", html)
		self.assertIn("<main>", html)
		self.assertIn("min-height:48px", _read("public", "css", "entry.css"))

	def test_entry_page_keeps_queue_and_api_contract(self):
		js = _read("public", "js", "entry.js")
		for needle in ("client_id", "submit_offline_entries", "get_session_info", "get_entry_choices", "css_entry_queue"):
			self.assertIn(needle, js)
