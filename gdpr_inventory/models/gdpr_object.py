import logging

from odoo import models,  fields,  api,  _
from odoo.exceptions import UserError, AccessError

_logger = logging.getLogger(__name__)

class gdpr_object(models.Model):
    _name = 'gdpr.object'
    _description = 'GDPR Object'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    name = fields.Char(string='Name', compute='_compute_name')
    gdpr_id = fields.Many2one(string='Inventory', comodel_name='gdpr.inventory')
    object_id = fields.Reference(string='Object', selection='_reference_models', compute='_get_object_id', inverse='_set_object_id', search='_search_object_id')
    object_model = fields.Char(string='Object Model')
    object_res_id = fields.Integer(string='Object ID')
    partner_id = fields.Many2one(string='Partners', comodel_name='res.partner')
    restricted = fields.Boolean(string='Restricted', help="This record has been restricted.")
    manual = fields.Boolean(string='Manual Action Required', help="This record needs attention.")

    # Legal hold: a preservation duty that outranks retention (Art. 5.1(e) vs.
    # Art. 17). Only a human sets and releases it; no cron may touch it.
    legal_hold = fields.Boolean(string='Legal Hold', default=False, index=True,
        help="This record is under legal hold and will not be restricted.")
    legal_hold_reason = fields.Text(string='Hold Reason',
        help="Why the record is preserved. Mandatory when a hold is set.")
    legal_hold_until = fields.Date(string='Hold Until', index=True,
        help="End date of the hold. Empty means the hold is open-ended.")
    legal_hold_set_by = fields.Many2one(comodel_name='res.users', string='Hold Set By', readonly=True)
    legal_hold_set_at = fields.Datetime(string='Hold Set At', readonly=True)
    legal_hold_expired = fields.Boolean(string='Hold Expired', compute='_compute_legal_hold_expired',
        search='_search_legal_hold_expired',
        help="The hold's end date has passed but the hold has not been released.")
    legal_hold_released_by = fields.Many2one(comodel_name='res.users', string='Hold Released By', readonly=True)
    legal_hold_released_at = fields.Datetime(string='Hold Released At', readonly=True)

    @api.depends('legal_hold', 'legal_hold_until')
    def _compute_legal_hold_expired(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.legal_hold_expired = bool(rec.legal_hold and rec.legal_hold_until and rec.legal_hold_until < today)

    @api.model
    def _search_legal_hold_expired(self, operator, value):
        if operator not in ('=', '!='):
            raise UserError(_("Unsupported operator %(operator)s for Hold Expired.") % {'operator': operator})
        today = fields.Date.context_today(self)
        expired = ['&', '&', ('legal_hold', '=', True), ('legal_hold_until', '!=', False), ('legal_hold_until', '<', today)]
        if (operator == '=') == bool(value):
            return expired
        return ['|', ('legal_hold', '=', False), ('legal_hold_until', '=', False)] + expired[1:]

    @api.constrains('legal_hold', 'legal_hold_reason')
    def _check_legal_hold_reason(self):
        for rec in self:
            if rec.legal_hold and not (rec.legal_hold_reason or '').strip():
                raise UserError(_("A legal hold must state a reason."))

    def _check_hold_officer(self):
        if not self.env.user.has_group('gdpr_inventory.group_gdpr_officer'):
            raise AccessError(_("Only GDPR Officers can set or release a legal hold. Please contact your system administrator if you believe this is an error."))

    def action_set_hold(self, reason, until=None):
        """Place the objects under legal hold. A human act, never a cron."""
        self._check_hold_officer()
        if not (reason or '').strip():
            raise UserError(_("A legal hold must state a reason."))
        self.write({
            'legal_hold': True,
            'legal_hold_reason': reason,
            'legal_hold_until': until or False,
            'legal_hold_set_by': self.env.user.id,
            'legal_hold_set_at': fields.Datetime.now(),
            'legal_hold_released_by': False,
            'legal_hold_released_at': False,
        })
        return True

    def action_open_hold_wizard(self):
        """Open the wizard that collects the mandatory reason and the optional end date."""
        self._check_hold_officer()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Set Legal Hold'),
            'res_model': 'gdpr.legal.hold.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_ids': self.ids, 'active_model': self._name},
        }

    def action_release_hold(self):
        """Release the hold. Only a human act; a scheduled action must never call this."""
        self._check_hold_officer()
        self.write({
            'legal_hold': False,
            'legal_hold_released_by': self.env.user.id,
            'legal_hold_released_at': fields.Datetime.now(),
        })
        return True

    @api.model
    def _cron_warn_expired_holds(self):
        """Warn the responsible user about expired holds. Never releases them.

        Each object is isolated: a dangling object reference must not abort the
        warning for the rest of the expired holds.
        """
        expired = self.search([('legal_hold_expired', '=', True)])
        warned = self.env['gdpr.object']
        for gdpr_object in expired:
            inventory = gdpr_object.gdpr_id
            if not inventory.user_id:
                continue
            try:
                with self.env.cr.savepoint():
                    gdpr_object.activity_schedule(
                        act_type_xmlid='mail.mail_activity_data_todo',
                        date_deadline=fields.Date.context_today(self),
                        summary=_("Legal hold expired: %s") % (gdpr_object.object_model and
                                                              '%s,%s' % (gdpr_object.object_model, gdpr_object.object_res_id) or
                                                              gdpr_object.id),
                        note=_("The legal hold on %(object)s (inventory '%(inventory)s') ended %(until)s and has not been released. Reason: %(reason)s. Review it and release the hold explicitly if the preservation duty is over.") % {
                            'object': '%s,%s' % (gdpr_object.object_model, gdpr_object.object_res_id),
                            'inventory': inventory.name,
                            'until': gdpr_object.legal_hold_until,
                            'reason': gdpr_object.legal_hold_reason or _('no reason stated'),
                        },
                        user_id=inventory.user_id.id,
                    )
            except Exception as e:
                _logger.exception('_cron_warn_expired_holds: could not warn about gdpr.object %s: %s', gdpr_object.id, e)
                continue
            warned |= gdpr_object
        return warned

    def _check_hold_officer(self):
        if not self.env.user.has_group('gdpr_inventory.group_gdpr_officer'):
            raise AccessError(_("Only GDPR Officers can set or release a legal hold. Please contact your system administrator if you believe this is an error."))

    def action_set_hold(self, reason, until=None):
        """Place the objects under legal hold. A human act, never a cron."""
        self._check_hold_officer()
        if not (reason or '').strip():
            raise UserError(_("A legal hold must state a reason."))
        self.write({
            'legal_hold': True,
            'legal_hold_reason': reason,
            'legal_hold_until': until or False,
            'legal_hold_set_by': self.env.user.id,
            'legal_hold_set_at': fields.Datetime.now(),
            'legal_hold_released_by': False,
            'legal_hold_released_at': False,
        })
        return True

    def action_release_hold(self):
        """Release the hold. Only a human act; a scheduled action must never call this."""
        self._check_hold_officer()
        self.write({
            'legal_hold': False,
            'legal_hold_released_by': self.env.user.id,
            'legal_hold_released_at': fields.Datetime.now(),
        })
        return True

    @api.model
    def _cron_warn_expired_holds(self):
        """Warn the responsible user about expired holds. Never releases them.

        Each object is isolated: a dangling object reference must not abort the
        warning for the rest of the expired holds.
        """
        expired = self.search([('legal_hold_expired', '=', True)])
        warned = self.env['gdpr.object']
        for gdpr_object in expired:
            inventory = gdpr_object.gdpr_id
            if not inventory.user_id:
                continue
            try:
                with self.env.cr.savepoint():
                    gdpr_object.activity_schedule(
                        act_type_xmlid='mail.mail_activity_data_todo',
                        date_deadline=fields.Date.context_today(self),
                        summary=_("Legal hold expired: %s") % (gdpr_object.object_model and
                                                              '%s,%s' % (gdpr_object.object_model, gdpr_object.object_res_id) or
                                                              gdpr_object.id),
                        note=_("The legal hold on %(object)s (inventory '%(inventory)s') ended %(until)s and has not been released. Reason: %(reason)s. Review it and release the hold explicitly if the preservation duty is over.") % {
                            'object': '%s,%s' % (gdpr_object.object_model, gdpr_object.object_res_id),
                            'inventory': inventory.name,
                            'until': gdpr_object.legal_hold_until,
                            'reason': gdpr_object.legal_hold_reason or _('no reason stated'),
                        },
                        user_id=inventory.user_id.id,
                    )
            except Exception as e:
                _logger.exception('_cron_warn_expired_holds: could not warn about gdpr.object %s: %s', gdpr_object.id, e)
                continue
            warned |= gdpr_object
        return warned

    def _compute_name(self):
        for rec in self:
            if rec.object_id and hasattr(rec.object_id, 'name'):
                rec.name = rec.object_id.name
            elif rec.object_id:
                rec.name = '%s, %s' % (rec.object_id._name, rec.object_id.id)
            else:
                rec.name = 'gdpr.object, %s' % rec.id

    @api.depends('object_model', 'object_res_id')
    def _get_object_id(self):
        for rec in self:
            if rec.object_model and rec.object_res_id:
                # browse(), not search(): search() returns a recordset whose
                # display_name is computed through this very field, which
                # recursed and left object_id empty.
                rec.object_id = self.env[rec.object_model].browse(rec.object_res_id)
            else:
                rec.object_id = False

    def _set_object_id(self):
        for rec in self:
            if rec.object_id:
                rec.object_res_id = rec.object_id.id
                rec.object_model = rec.object_id._name
            else:
                rec.object_res_id = False
                rec.object_model = False

    @api.model
    def _search_object_id(self, operator, value):
        _logger.debug('_search_object_id; operator: %s, value: %s' % (operator, value))
        if operator in ('in', 'not in'):
            if operator == 'in':
                op_m = '='
                ao1 = '&'
                ao2 = '|'
            else:
                op_m = '!='
                ao1 = '|'
                ao2 = '&'
            ids = {}
            for v in value:
                m, id = v.split(',')
                if m not in ids:
                    ids[m] = []
                ids[m].append(int(id))
            res = []
            for model in ids:
                if res:
                    res = [ao2] + res
                res += [ao1, ('object_model', op_m, model), ('object_res_id', operator, ids[model])]
        elif value:
            res = ['&', ('object_model', operator, value.split(',')[0]), ('object_res_id', operator, int(value.split(',')[1]))]
        else:
            res = ['&', ('object_model', operator, value), ('object_res_id', operator, value)]
        _logger.debug(res)
        return res

    @api.model
    def _reference_models(self):
        # sudo: base grants ir.model read to Administration/Settings only, but the
        # reference field needs the selection for every user who may open a
        # gdpr.object. Without it a GDPR officer cannot even read the record name.
        models = self.env['ir.model'].sudo().search([('state', '!=', 'manual')])
        return [(model.model, model.name) for model in models]