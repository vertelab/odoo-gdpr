from odoo import models, fields, api, _
from odoo.exceptions import UserError, AccessError, ValidationError
import logging

_logger = logging.getLogger(__name__)

class GDPRInventory(models.Model):
    _name = "gdpr.inventory"
    _description = "GDPR Inventory"
    _inherit = ['gdpr.inventory','tier.validation']
    _state_from = ["draft"]
    _state_to = ["ongoing", "deprecated"]
    _tier_validation_manual_config = False

    def set_ongoing(self):
        self.write({"state": "ongoing"})

    def set_draft(self):
        self.write({"state": "draft"})

    def restrict_objects(self):
        """Run the retention and return its summary.

        The state is written only when the run is not a dry run: a dry run
        reports, it does not act, and moving the record to Deprecated would be
        acting. The return value is passed through — callers read the summary
        to report holds and failures, and dropping it left them with None.
        """
        summary = super().restrict_objects()
        if not self.dry_run and self.state == 'ongoing':
            self.write({"state": "deprecated"})
        return summary