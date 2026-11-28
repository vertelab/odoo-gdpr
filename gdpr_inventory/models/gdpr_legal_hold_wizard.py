import logging

from odoo import models, fields, api, _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class gdpr_legal_hold_wizard(models.TransientModel):
    _name = 'gdpr.legal.hold.wizard'
    _description = 'Set Legal Hold'

    object_ids = fields.Many2many(comodel_name='gdpr.object', string='Objects', required=True)
    reason = fields.Text(string='Reason', required=True,
        help="Why these records are preserved. Required: a hold without a stated reason is unusable in an audit.")
    until = fields.Date(string='Hold Until',
        help="End date of the hold. Leave empty for an open-ended hold. The date warns, it never releases.")

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'object_ids' in fields_list and not res.get('object_ids'):
            active_ids = self.env.context.get('active_ids') or []
            if active_ids:
                res['object_ids'] = [(6, 0, active_ids)]
        return res

    def action_confirm(self):
        self.ensure_one()
        if not (self.reason or '').strip():
            raise UserError(_("A legal hold must state a reason."))
        self.object_ids.action_set_hold(self.reason, self.until)
        _logger.info('gdpr.legal.hold.wizard: hold set on gdpr.object %s by %s until %s',
                     self.object_ids.ids, self.env.user.name, self.until or 'open-ended')
        return {'type': 'ir.actions.act_window_close'}
