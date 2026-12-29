"""The approver journey with real users and real records: rule, request, decision, escalation, delegation.

test_approvals.py covers how rules and delegations are chosen. This file runs the whole path, so a change
that breaks asking, deciding, escalating or covering for someone is caught.
"""
import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, getdate, now_datetime, nowdate

from css_group_core import approvals
from css_group_core.starter_setup import _evidence_file
from css_group_core.test_security_review import make_user, remove_users

COMPANY = "CSS Group"
DOCTYPE = "CSS Loss Tolerance"
ROLE = "CSS Core Manager"
# Real approvers also hold an ERPNext role, because the engine checks Company read access (see the test below).


class TestApprovalJourney(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Company", COMPANY):
			raise cls.skipTest(cls, "needs the CSS Group company")
		for tag in ("maker", "checker", "requester", "approver", "backup", "cover"):
			setattr(cls, tag, make_user("aj" + tag, [ROLE, "Stock User"]))
		cls.planner = make_user("ajplanner", ["CSS Production Planner"])

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		remove_users()
		frappe.db.rollback()
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.delete("CSS Approval Request")
		frappe.db.delete("CSS Approval Delegation")
		frappe.db.delete("CSS Approval Workflow Rule")

	# ---- helpers
	def _activate(self, doc):
		"""One manager prepares, a different manager activates (maker-checker)."""
		frappe.set_user(self.maker)
		doc.insert()
		frappe.set_user(self.checker)
		doc.reload()
		doc.submit()
		frappe.set_user("Administrator")
		return doc

	def _rule(self, escalation_hours=0):
		return self._activate(frappe.get_doc({
			"doctype": "CSS Approval Workflow Rule", "rule_code": "AJ-RULE", "reference_doctype": DOCTYPE,
			"company": COMPANY, "approval_role": ROLE,
			"escalation_role": ROLE if escalation_hours else None, "escalation_after_hours": escalation_hours,
			"valid_from": add_days(nowdate(), -1), "valid_to": add_days(nowdate(), 30),
		}))

	def _delegation(self, delegator, delegate):
		return self._activate(frappe.get_doc({
			"doctype": "CSS Approval Delegation", "delegation_code": "AJ-DEL", "delegator": delegator,
			"delegate": delegate, "approval_role": ROLE, "company": COMPANY,
			"valid_from": add_days(nowdate(), -1), "valid_to": add_days(nowdate(), 5),
			"reason": "Away on leave",
		}))

	_year = 2040

	def _draft(self):
		frappe.set_user(self.requester)
		TestApprovalJourney._year += 1  # each test gets its own dates, so approved records never overlap
		doc = frappe.get_doc({
			"doctype": DOCTYPE, "company": COMPANY, "tolerance_percent": 3,
			"valid_from": getdate(f"{self._year}-01-01"), "valid_to": getdate(f"{self._year}-12-31"),
			"approved_by": self.approver, "source_evidence": _evidence_file(), "is_active": 1,
		})
		doc.insert()
		return doc

	def _ask(self, doc, approver=None, escalation=None):
		frappe.set_user(self.requester)
		return approvals.request_css_approval(DOCTYPE, doc.name, approver or self.approver, escalation)

	# ---- tests
	def test_no_rule_means_no_request(self):
		doc = self._draft()
		with self.assertRaises(frappe.ValidationError):
			self._ask(doc)

	def test_submit_is_blocked_until_an_approval_request_is_decided(self):
		self._rule()
		doc = self._draft()
		with self.assertRaises(frappe.ValidationError):
			doc.submit()

	def test_request_approve_and_submit(self):
		self._rule()
		doc = self._draft()
		request = self._ask(doc)
		self.assertEqual(frappe.db.get_value("CSS Approval Request", request, "status"), "Pending")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": request, "allocated_to": self.approver}))

		frappe.set_user(self.approver)
		out = approvals.decide_css_approval_request(request, "Approve", "Checked against the signed limits")
		self.assertEqual(out["status"], "Approved")
		doc.reload()
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual(doc.approved_by, self.approver)
		self.assertEqual(frappe.db.get_value("CSS Approval Request", request, "decision_by"), self.approver)

	def test_rejection_keeps_the_record_a_draft_and_needs_a_reason(self):
		self._rule()
		doc = self._draft()
		request = self._ask(doc)
		frappe.set_user(self.approver)
		with self.assertRaises(frappe.ValidationError):
			approvals.decide_css_approval_request(request, "Reject", "  ")
		approvals.decide_css_approval_request(request, "Reject", "Limit is too loose")
		doc.reload()
		self.assertEqual(doc.docstatus, 0)
		self.assertEqual(frappe.db.get_value("CSS Approval Request", request, "status"), "Rejected")

	def test_the_wrong_people_cannot_decide_or_be_chosen(self):
		self._rule()
		doc = self._draft()
		frappe.set_user(self.requester)
		with self.assertRaises(frappe.ValidationError):  # cannot pick yourself
			approvals.request_css_approval(DOCTYPE, doc.name, self.requester)
		with self.assertRaises(frappe.ValidationError):  # lacks the role
			approvals.request_css_approval(DOCTYPE, doc.name, self.planner)
		request = self._ask(doc)
		for outsider in (self.requester, self.backup, self.planner):
			frappe.set_user(outsider)
			with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
				approvals.decide_css_approval_request(request, "Approve", "I say so")
		doc.reload()
		self.assertEqual(doc.docstatus, 0)

	def test_an_edit_after_the_request_voids_the_approval(self):
		self._rule()
		doc = self._draft()
		request = self._ask(doc)
		frappe.set_user(self.requester)
		doc.reload()
		doc.tolerance_percent = 9
		doc.save()
		frappe.set_user(self.approver)
		with self.assertRaises(frappe.ValidationError):
			approvals.decide_css_approval_request(request, "Approve", "Looks fine")

	def test_overdue_request_escalates_and_only_the_new_approver_can_decide(self):
		self._rule(escalation_hours=4)
		doc = self._draft()
		frappe.set_user(self.requester)
		with self.assertRaises(frappe.ValidationError):  # an escalation approver is required
			approvals.request_css_approval(DOCTYPE, doc.name, self.approver)
		request = self._ask(doc, escalation=self.backup)
		frappe.set_user("Administrator")
		approvals.escalate_due_approvals()  # not due yet
		self.assertEqual(frappe.db.get_value("CSS Approval Request", request, "status"), "Pending")

		frappe.db.set_value("CSS Approval Request", request, "due_on", add_to_date(now_datetime(), hours=-1))
		approvals.escalate_due_approvals()
		row = frappe.db.get_value("CSS Approval Request", request, ["status", "current_approver"], as_dict=True)
		self.assertEqual((row.status, row.current_approver), ("Escalated", self.backup))
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": request, "allocated_to": self.backup, "status": "Open"}))

		frappe.set_user(self.approver)  # the original approver has been replaced
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			approvals.decide_css_approval_request(request, "Approve", "Too late")
		frappe.set_user(self.backup)
		self.assertEqual(approvals.decide_css_approval_request(request, "Approve", "Covering")["status"], "Approved")

	def test_delegate_can_decide_while_the_delegation_is_valid(self):
		self._rule()
		self._delegation(self.approver, self.cover)
		doc = self._draft()
		request = self._ask(doc)
		self.assertEqual(frappe.db.get_value("CSS Approval Request", request, "current_approver"), self.cover)
		frappe.set_user(self.cover)
		approvals.decide_css_approval_request(request, "Approve", "Covering for the approver")
		row = frappe.db.get_value("CSS Approval Request", request, ["status", "decision_by", "primary_approver", "delegation"], as_dict=True)
		self.assertEqual((row.status, row.decision_by, row.primary_approver), ("Approved", self.cover, self.approver))
		self.assertTrue(row.delegation, "the cover must be recorded against the delegation used")

	def test_a_second_request_is_refused_while_one_is_open(self):
		self._rule()
		doc = self._draft()
		self._ask(doc)
		with self.assertRaises(frappe.ValidationError):
			self._ask(doc)

	def test_an_approver_with_only_the_css_role_cannot_be_chosen_for_a_company_wide_rule(self):
		"""Documents a behaviour to know about: the CSS role alone is not enough, ERPNext Company access is needed too."""
		self._rule()
		bare = make_user("ajbare", [ROLE])
		doc = self._draft()
		frappe.set_user(self.requester)
		with self.assertRaises(frappe.ValidationError):
			approvals.request_css_approval(DOCTYPE, doc.name, bare)
