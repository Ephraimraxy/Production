from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime, getdate

from css_group_core.maintenance_hours import hours_status
from css_group_core.operational_controls import calculate_repair_timeline
from css_group_core.safety import summarise_checklist


class CSSMaintenanceEvent(Document):
	def validate(self):
		self.validate_asset_unit()
		self.validate_dates()
		self.validate_completion()
		self.set_hours_due()
		self.set_status()

	def validate_asset_unit(self):
		asset = frappe.get_doc("Asset", self.asset)
		asset.check_permission("read")
		if asset.company != self.company:
			frappe.throw(_("The Maintenance Event Company must match the Asset."))
		asset_unit = frappe.db.get_value("Asset", self.asset, "css_organizational_unit")
		if asset_unit and asset_unit != self.css_organizational_unit:
			frappe.throw(_("The Maintenance Event unit must match the Asset unit."))

	def validate_dates(self):
		if self.last_service_date and self.next_service_date:
			if getdate(self.next_service_date) < getdate(self.last_service_date):
				frappe.throw(_("Next service date cannot be before the last service date."))
		if self.last_service_date and self.maintenance_interval_days:
			next_date = getdate(self.last_service_date) + timedelta(days=int(self.maintenance_interval_days))
			if self.next_service_date and getdate(self.next_service_date) != next_date:
				frappe.throw(_("Next service date must match the configured maintenance interval."))
			self.next_service_date = next_date
		if self.started_at and self.completed_at:
			if get_datetime(self.completed_at) < get_datetime(self.started_at):
				frappe.throw(_("Completion time cannot be before repair start time."))
		self.set_repair_timeline()

	def set_hours_due(self):
		if not self.meter_interval:
			self.meter_next_due = self.hours_remaining = self.hours_status = None
			return
		try:
			result = hours_status(self.meter_current or self.meter_last or 0, self.meter_last or 0, self.meter_interval)
		except ValueError as error:
			frappe.throw(_(str(error)))
		self.meter_next_due = result["next_due_hours"]
		self.hours_remaining = result["hours_remaining"]
		self.hours_status = result["status"]

	def set_repair_timeline(self):
		try:
			timeline = calculate_repair_timeline(
				get_datetime(self.broke_down_at) if self.broke_down_at else None,
				get_datetime(self.started_at) if self.started_at else None,
				get_datetime(self.completed_at) if self.completed_at else None,
			)
		except ValueError as error:
			frappe.throw(_(str(error)))
		self.minutes_to_start = timeline["minutes_to_start"]
		self.total_repair_minutes = timeline["total_repair_minutes"]
		self.total_downtime_minutes = timeline["total_downtime_minutes"]

	def validate_completion(self):
		if self.docstatus == 1:
			if not (self.work_performed or "").strip():
				frappe.throw(_("Document the work performed before submitting a maintenance event."))
			if not self.source_evidence:
				frappe.throw(_("Attach maintenance evidence before submission."))
			if self.event_type in ("Breakdown", "Repair"):
				missing = [
					label
					for label, value in (
						(_("Broke Down At"), self.broke_down_at),
						(_("Repair Start"), self.started_at),
						(_("Repair Completion"), self.completed_at),
						(_("Repair Type"), self.repair_category),
					)
					if not value
				]
				if missing:
					frappe.throw(
						_("A breakdown or repair needs these before submission: {0}.").format(
							", ".join(missing)
						)
					)
			if self.lifecycle_status == "Completed" and not self.completed_at:
				frappe.throw(_("A completed maintenance event requires a completion timestamp."))

	def set_status(self):
		if self.docstatus == 2:
			self.status = "Cancelled"
		elif self.docstatus == 1:
			self.status = self.lifecycle_status or "Open"
		else:
			self.status = self.lifecycle_status or ("Planned" if self.event_type == "Preventive" else "Open")

	def before_submit(self):
		self.validate_completion()

	def before_cancel(self):
		if frappe.db.exists(
			"CSS Safety Incident",
			{"maintenance_event": self.name, "docstatus": ["<", 2]},
		):
			frappe.throw(_("Cancel linked safety incidents before cancelling this maintenance event."))


class CSSSafetyInspection(Document):
	def validate(self):
		self.validate_checklist()
		self.validate_evidence()
		self.set_status()

	def validate_checklist(self):
		required = (bool(self.ppe_checked), bool(self.first_aid_available), bool(self.fire_extinguisher_available))
		ready = all(required)
		self.load_template_items()
		if self.checklist_items:
			answered_all = all(row.response for row in self.checklist_items)
			if self.docstatus == 1 and not answered_all:
				frappe.throw(_("Answer every checklist item before submitting."))
			if answered_all:
				try:
					summary = summarise_checklist(
						[{"response": r.response, "critical": r.is_critical} for r in self.checklist_items]
					)
				except ValueError as error:
					frappe.throw(_(str(error)))
				self.checklist_status = summary["status"]
				ready = ready and summary["status"] != "Not Ready"
		self.readiness_status = "Ready" if ready else "Not Ready"

	def load_template_items(self):
		if not self.checklist_template or self.checklist_items:
			return
		template = frappe.get_doc("CSS Safety Checklist Template", self.checklist_template)
		if not template.is_enabled:
			frappe.throw(_("This checklist template is disabled."))
		for item in template.items:
			self.append("checklist_items", {"question": item.question, "is_critical": item.is_critical})

	def validate_evidence(self):
		if self.docstatus == 1 and not self.source_evidence:
			frappe.throw(_("Attach inspection evidence before submission."))
		if self.docstatus == 1 and not (self.inspection_notes or "").strip():
			frappe.throw(_("Record the safety inspection findings before submission."))

	def set_status(self):
		self.status = {
			0: "Draft",
			1: "Completed",
			2: "Cancelled",
		}.get(self.docstatus, "Draft")

	def before_submit(self):
		self.validate_evidence()


class CSSSafetyIncident(Document):
	def validate(self):
		self.validate_context()
		self.validate_investigation()
		self.set_status()

	def validate_context(self):
		if self.injury_occurred and not (self.injury_details or "").strip():
			frappe.throw(_("Describe the injury details for an incident with an injury."))
		if self.maintenance_event:
			maintenance = frappe.get_doc("CSS Maintenance Event", self.maintenance_event)
			maintenance.check_permission("read")
			if (
				maintenance.company != self.company
				or maintenance.css_organizational_unit != self.css_organizational_unit
			):
				frappe.throw(_("The maintenance event must match the incident Company and unit."))

	def validate_investigation(self):
		requires_investigation = (
			self.severity in ("High", "Critical")
			or bool(self.injury_occurred)
			or float(self.downtime_minutes or 0) > 0
		)
		self.requires_investigation = 1 if requires_investigation else 0
		if self.docstatus == 1:
			if not self.source_evidence:
				frappe.throw(_("Attach incident evidence before submission."))
			if requires_investigation and not (self.investigation_summary or "").strip():
				frappe.throw(_("Record the investigation summary for this incident."))
			if requires_investigation and not (self.corrective_action or "").strip():
				frappe.throw(_("Record corrective action for this incident."))
			if requires_investigation and not self.investigator:
				frappe.throw(_("Assign an investigator for this incident."))
			if requires_investigation and not self.investigation_due:
				frappe.throw(_("Set an investigation due date for this incident."))
			if self.lifecycle_status == "Closed" and not self.closed_at:
				frappe.throw(_("A closed incident requires a closure timestamp."))
			if self.lifecycle_status == "Closed" and not (self.closure_evidence or "").strip():
				frappe.throw(_("Attach closure evidence before closing an incident."))

	def set_status(self):
		if self.docstatus == 2:
			self.status = "Cancelled"
		elif self.docstatus == 1:
			self.status = self.lifecycle_status or ("Closed" if not self.requires_investigation else "Investigation")
		else:
			self.status = "Reported"

	def before_submit(self):
		self.validate_investigation()
