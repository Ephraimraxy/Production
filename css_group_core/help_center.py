"""Guided tour, help topics and the written guide.

One file of content (help_content.json) feeds the tour, the assistant and the written guides, so they
cannot disagree. Admin versus user is decided on the server from the signed-in person's roles; the browser
is only told the answer.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

import frappe
from frappe import _

CONTENT_FILE = Path(__file__).with_name("help_content.json")
ADMIN_ROLES = ("System Manager", "CSS Core Manager")
TOUR_KEY = "css_tour_seen_{mode}"


@lru_cache(maxsize=1)
def _load_content():
	return json.loads(CONTENT_FILE.read_text(encoding="utf-8"))


def get_content():
	"""A fresh copy, so a caller can never change the cached text."""
	return json.loads(json.dumps(_load_content()))


def get_mode(user=None):
	"""'admin' for System Managers and CSS Core Managers, otherwise 'user'. Guests get 'user'."""
	user = user or frappe.session.user
	if user == "Administrator":
		return "admin"
	roles = set(frappe.get_roles(user))
	return "admin" if roles.intersection(ADMIN_ROLES) else "user"


def can_use_help(user=None):
	user = user or frappe.session.user
	if user == "Guest":
		return False
	roles = set(frappe.get_roles(user))
	return bool(roles.intersection(ADMIN_ROLES) or any(role.startswith("CSS ") for role in roles))


def topics_for(mode):
	"""Admins see everything; everyone else sees only the topics meant for everyone."""
	topics = get_content()["topics"]
	if mode == "admin":
		return topics
	return [topic for topic in topics if topic["audience"] == "everyone"]


def tour_steps(mode):
	return get_content()["tour"][mode if mode in ("admin", "user") else "user"]


def _stem(word):
	for ending in ("ing", "ed", "es", "s"):
		if word.endswith(ending) and len(word) - len(ending) >= 4:
			return word[: -len(ending)]
	return word


def _tokens(text):
	return {_stem(t) for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def search_topics(query, mode, limit=3):
	"""Rank topics by how many of the question's words they contain. Titles and keywords count most."""
	words = _tokens(query)
	if not words:
		return []
	scored = []
	for topic in topics_for(mode):
		title = _tokens(topic["title"])
		keywords = set()
		for keyword in topic.get("keywords", []):
			keywords |= _tokens(keyword)
		body = _tokens(topic["summary"]) | _tokens(" ".join(topic["steps"]))
		score = 3 * len(words & title) + 3 * len(words & keywords) + len(words & body)
		phrase_hit = any(k.lower() in (query or "").lower() for k in topic.get("keywords", []) if " " in k)
		if phrase_hit:
			score += 5
		if score:
			scored.append((score, topic))
	scored.sort(key=lambda pair: -pair[0])
	return [topic for _score, topic in scored[:limit]]


def get_topic(topic_id, mode):
	return next((t for t in topics_for(mode) if t["id"] == topic_id), None)


def boot_session(bootinfo):
	"""Tell the browser, once per page load, whether to show the help button and the first-time tour."""
	user = frappe.session.user
	if not can_use_help(user):
		return
	mode = get_mode(user)
	version = get_content()["version"]
	seen = frappe.defaults.get_user_default(TOUR_KEY.format(mode=mode), user)
	bootinfo.css_help = {
		"mode": mode,
		"version": version,
		"tour_due": str(seen or "") != str(version),
	}


@frappe.whitelist()
def get_tour():
	"""The steps for this person's mode, plus the welcome card."""
	_require_help_user()
	mode = get_mode()
	content = get_content()
	return {
		"mode": mode,
		"welcome": content["welcome"][mode],
		"steps": tour_steps(mode),
		"suggestions": content["suggestions"][mode],
		"version": content["version"],
	}


@frappe.whitelist()
def mark_tour_seen():
	"""Remember that this person has finished or skipped the tour for the current content version."""
	_require_help_user()
	mode = get_mode()
	frappe.defaults.set_user_default(TOUR_KEY.format(mode=mode), str(get_content()["version"]), frappe.session.user)
	return {"ok": True}


@frappe.whitelist()
def reset_tour(user=None):
	"""Make the tour show again. A person can reset their own; an admin can reset anyone's."""
	_require_help_user()
	target = user or frappe.session.user
	if target != frappe.session.user and get_mode() != "admin":
		frappe.throw(_("Only an administrator can reset another person's tour."), frappe.PermissionError)
	for mode in ("admin", "user"):
		frappe.defaults.clear_default(TOUR_KEY.format(mode=mode), parent=target)
	return {"ok": True}


@frappe.whitelist()
def get_guide():
	"""The written guide for this person's mode: topics, glossary and the tour list."""
	_require_help_user()
	mode = get_mode()
	content = get_content()
	return {
		"mode": mode,
		"topics": topics_for(mode),
		"glossary": content["glossary"],
		"suggestions": content["suggestions"][mode],
	}


@frappe.whitelist()
def list_enrolled_users():
	"""Enabled people an administrator may act as. Administrators only; never shown before sign-in."""
	_require_help_user()
	if get_mode() != "admin":
		frappe.throw(_("Only an administrator can see this list."), frappe.PermissionError)
	rows = frappe.get_all(
		"User",
		filters={"enabled": 1, "name": ["not in", ["Administrator", "Guest", frappe.session.user]], "user_type": "System User"},
		fields=["name", "full_name"],
		order_by="full_name asc",
		limit=500,
	)
	return rows


def _require_help_user():
	if not can_use_help():
		frappe.throw(_("Sign in with a CSS account to use Help."), frappe.PermissionError)


def render_guide_markdown(mode):
	"""The same content as plain Markdown, for the repo's docs folder. A test keeps the files in step."""
	content = get_content()
	title = "Administrator guide" if mode == "admin" else "User guide"
	lines = [
		f"# CSS Production Suite: {title}",
		"",
		"Written in plain words. Everything here is also inside the app: press **Help** at the bottom right of any page.",
		"This file is generated from `css_group_core/help_content.json`; edit that file, not this one.",
		"",
		"## Words you will see",
		"",
	]
	for item in content["glossary"]:
		lines.append(f"* **{item['term']}**: {item['meaning']}")
	lines += ["", "## The tour", ""]
	for number, step in enumerate(tour_steps(mode), start=1):
		lines.append(f"{number}. **{step['title']}**. {step['body']}")
	lines += ["", "## How to do things", ""]
	for topic in topics_for(mode):
		lines += [f"### {topic['title']}", "", topic["summary"], ""]
		for number, step in enumerate(topic["steps"], start=1):
			lines.append(f"{number}. {step}")
		lines += ["", f"Where: `{topic['route']}`", ""]
	return "\n".join(lines).rstrip("\n") + "\n"


def render_guides():
	"""bench execute css_group_core.help_center.render_guides: rewrite docs/ADMIN_GUIDE.md and USER_GUIDE.md."""
	docs = Path(__file__).resolve().parent.parent / "docs"
	docs.mkdir(exist_ok=True)
	for mode, name in (("admin", "ADMIN_GUIDE.md"), ("user", "USER_GUIDE.md")):
		(docs / name).write_text(render_guide_markdown(mode), encoding="utf-8")
