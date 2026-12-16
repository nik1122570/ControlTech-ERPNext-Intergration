from frappe.model.document import Document


class ControltechIntegrationSettings(Document):
    def validate(self):
        import frappe
        if not 1 <= int(self.catchup_days or 7) <= 31:
            frappe.throw("Catchup days must be between 1 and 31")
        if self.enabled:
            from bmg_controltech.jobs import check_ready
            check_ready(self, "locations")
            check_ready(self, "activity")
