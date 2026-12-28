import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from css_group_core.configuration_snapshot import (
	build_production_plan_snapshot,
	canonical_snapshot_json,
	parse_and_verify_snapshot,
	snapshot_digest,
)


class FakeDocument:
	def __init__(self, doctype, name, **fields):
		self.doctype = doctype
		self.name = name
		self.modified = fields.pop("modified", "2026-01-01 00:00:00")
		self.docstatus = fields.pop("docstatus", 1)
		self.fields = fields

	def __getattr__(self, fieldname):
		return self.fields.get(fieldname)

	def as_dict(self):
		return {
			"doctype": self.doctype,
			"name": self.name,
			"modified": self.modified,
			"docstatus": self.docstatus,
			**self.fields,
		}

	def check_permission(self, ptype):
		return True


class FakeRow(dict):
	def __init__(self, **fields):
		super().__init__(fields)

	def __getattr__(self, fieldname):
		return self.get(fieldname)

	def as_dict(self):
		return dict(self)


class TestConfigurationSnapshot(unittest.TestCase):
	def setUp(self):
		self.payload = {
			"schema_version": 1,
			"plan": {"item_code": "STARTER-FG", "revision": 1},
			"bom": {"items": [{"item_code": "STARTER-RM", "qty": 2}]},
		}

	def test_canonical_json_and_digest_are_order_independent(self):
		reordered = {
			"bom": self.payload["bom"],
			"plan": self.payload["plan"],
			"schema_version": 1,
		}
		self.assertEqual(canonical_snapshot_json(self.payload), canonical_snapshot_json(reordered))
		self.assertEqual(snapshot_digest(self.payload), snapshot_digest(reordered))

	def test_snapshot_round_trip_verifies_hash(self):
		serialized = canonical_snapshot_json(self.payload)
		self.assertEqual(
			parse_and_verify_snapshot(serialized, snapshot_digest(self.payload)),
			self.payload,
		)

	def test_snapshot_tampering_is_rejected(self):
		serialized = canonical_snapshot_json(self.payload)
		mutated = json.loads(serialized)
		mutated["bom"]["items"][0]["qty"] = 3
		with self.assertRaisesRegex(ValueError, "integrity check"):
			parse_and_verify_snapshot(canonical_snapshot_json(mutated), snapshot_digest(self.payload))

	def test_unknown_snapshot_version_is_rejected(self):
		payload = {**self.payload, "schema_version": 99}
		with self.assertRaisesRegex(ValueError, "version is unsupported"):
			parse_and_verify_snapshot(canonical_snapshot_json(payload), snapshot_digest(payload))

	@patch("css_group_core.configuration_snapshot.frappe.get_all", return_value=[])
	def test_plan_snapshot_captures_effective_source_configuration(self, _get_all):
		documents = {
			("Company", "CSS Group"): FakeDocument(
				"Company", "CSS Group", default_wip_warehouse="WIP - CSS"
			),
			("CSS Production Calendar", "CAL-1"): FakeDocument(
				"CSS Production Calendar", "CAL-1", holiday_list=None
			),
			("CSS Production Routing Approval", "APP-1"): FakeDocument(
				"CSS Production Routing Approval", "APP-1", routing="ROUTE-1"
			),
			("Routing", "ROUTE-1"): FakeDocument("Routing", "ROUTE-1", operations=[]),
			("BOM", "BOM-1"): FakeDocument(
				"BOM",
				"BOM-1",
				items=[FakeRow(item_code="RM-1", qty=2, bom_no=None)],
			),
		}
		plan = SimpleNamespace(
			name="PLAN-1",
			revision=1,
			plan_code="PLAN-1",
			company="CSS Group",
			css_organizational_unit="UNIT-1",
			planning_from_date="2026-01-01",
			planning_to_date="2026-01-31",
			item_code="FG-1",
			annual_target_qty=100,
			target_uom="Kg",
			material_warehouse="RAW - CSS",
			finished_goods_warehouse="FG - CSS",
			production_calendar="CAL-1",
			approved_by="approver@example.com",
			approved_on="2025-12-20 10:00:00",
			exception_approval_note=None,
			bom="BOM-1",
			shift_allocations=[],
		)

		with patch(
			"css_group_core.configuration_snapshot.frappe.get_doc",
			side_effect=lambda doctype, name: documents[(doctype, name)],
		):
			payload = build_production_plan_snapshot(
				plan, SimpleNamespace(name="APP-1")
			)

		self.assertEqual(
			payload["company"]["data"]["default_wip_warehouse"], "WIP - CSS"
		)
		self.assertEqual(payload["bom"]["data"]["items"][0]["item_code"], "RM-1")
		self.assertEqual(payload["routing_approval"]["name"], "APP-1")
		self.assertEqual(payload["plan"]["approved_by"], "approver@example.com")
