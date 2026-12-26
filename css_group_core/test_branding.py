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
		self.assertIn("css-group-logo.png", css)
		self.assertIn("login-poster.webp", css)
		self.assertNotIn("#206e33", css)  # the green belongs to the other site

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
