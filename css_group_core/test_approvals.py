import unittest
from unittest.mock import patch

import frappe

from css_group_core.approvals import (
	_eligible_users,
	enforce_approval_request,
	select_effective_delegation,
	select_effective_rule,
)


class TestApprovalPolicySelection(unittest.TestCase):
	def test_rule_selection_prefers_unit_scope_over_company_scope(self):
		rules = [
			frappe._dict(
				name="GLOBAL",
				reference_doctype="CSS Production Plan",
				company=None,
				css_organizational_unit=None,
				valid_from="2025-01-01",
				valid_to="2027-12-31",
			),
			frappe._dict(
				name="COMPANY",
				reference_doctype="CSS Production Plan",
				company="CSS Group",
				css_organizational_unit=None,
				valid_from="2025-01-01",
				valid_to="2027-12-31",
			),
			frappe._dict(
				name="UNIT",
				reference_doctype="CSS Production Plan",
				company="CSS Group",
				css_organizational_unit="UNIT-1",
				valid_from="2025-01-01",
				valid_to="2027-12-31",
			),
		]

		selected = select_effective_rule(
			rules, "CSS Production Plan", "CSS Group", "UNIT-1", "2026-03-01"
		)

		self.assertEqual(selected.name, "UNIT")

	def test_rule_selection_returns_none_outside_doctype_or_effective_period(self):
		rule = frappe._dict(
			name="RULE",
			reference_doctype="CSS Production Plan",
			company="CSS Group",
			css_organizational_unit=None,
			valid_from="2026-01-01",
			valid_to="2026-01-31",
		)

		self.assertIsNone(
			select_effective_rule(
				[rule], "CSS Production Plan", "CSS Group", None, "2026-02-01"
			)
		)
		self.assertIsNone(
			select_effective_rule(
				[rule], "CSS Quality Specification", "CSS Group", None, "2026-01-15"
			)
		)

	def test_duplicate_equally_specific_rules_are_rejected(self):
		rules = [
			frappe._dict(
				name=name,
				reference_doctype="CSS Production Plan",
				company="CSS Group",
				css_organizational_unit="UNIT-1",
				valid_from="2026-01-01",
				valid_to="2026-12-31",
			)
			for name in ("RULE-A", "RULE-B")
		]

		with self.assertRaisesRegex(ValueError, "More than one effective approval rule"):
			select_effective_rule(
				rules, "CSS Production Plan", "CSS Group", "UNIT-1", "2026-03-01"
			)

	def test_delegation_selection_prefers_unit_scope(self):
		delegations = [
			frappe._dict(
				name="COMPANY",
				delegator="approver@example.invalid",
				delegate="company-delegate@example.invalid",
				approval_role="CSS Production Approver",
				company="CSS Group",
				css_organizational_unit=None,
				valid_from="2025-01-01",
				valid_to="2027-12-31",
			),
			frappe._dict(
				name="UNIT",
				delegator="approver@example.invalid",
				delegate="unit-delegate@example.invalid",
				approval_role="CSS Production Approver",
				company="CSS Group",
				css_organizational_unit="UNIT-1",
				valid_from="2025-01-01",
				valid_to="2027-12-31",
			),
		]

		selected = select_effective_delegation(
			delegations,
			"approver@example.invalid",
			"CSS Production Approver",
			"CSS Group",
			"UNIT-1",
			"2026-03-01",
		)

		self.assertEqual(selected.delegate, "unit-delegate@example.invalid")

	@patch("css_group_core.approvals.frappe.get_all", return_value=["planner", "approver"])
	@patch("css_group_core.approvals._has_role_and_scope", return_value=True)
	@patch("css_group_core.approvals.frappe.has_permission")
	def test_eligible_approvers_must_be_allowed_to_submit_the_source(
		self, has_permission, _has_role_and_scope, _get_all
	):
		has_permission.side_effect = lambda _doctype, ptype, user: (
			ptype == "submit" and user == "approver"
		)

		eligible = _eligible_users(
			"CSS Production Approver", "CSS Group", "UNIT-1", "CSS Production Plan"
		)

		self.assertEqual(eligible, ["approver"])

	@patch("css_group_core.approvals.get_active_approval_rule", return_value=None)
	@patch(
		"css_group_core.approvals._latest_request",
		return_value=[frappe._dict(name="REQUEST-1")],
	)
	@patch("css_group_core.approvals.frappe.get_doc")
	@patch(
		"css_group_core.approvals.frappe.db.get_value",
		return_value="2026-03-01 10:00:00",
	)
	@patch("css_group_core.approvals.frappe.session")
	def test_submit_enforcement_compares_persisted_source_revision(
		self, session, _get_value, get_doc, _latest_request, _rule
	):
		session.user = "approver@example.invalid"
		request = frappe._dict(
			status="Approved",
			decision_by=session.user,
			requester="requester@example.invalid",
			source_owner="owner@example.invalid",
			source_modified="2026-03-01 10:00:00",
		)
		get_doc.return_value = request
		doc = frappe._dict(
			doctype="CSS Production Plan",
			name="PLAN-1",
			company="CSS Group",
			css_organizational_unit="UNIT-1",
			modified="2026-03-01 10:05:00",
			meta=frappe._dict(has_field=lambda _fieldname: False),
		)

		enforce_approval_request(doc)
