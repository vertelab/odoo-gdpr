import logging
from datetime import time
from datetime import datetime
from dateutil.relativedelta import relativedelta

from odoo import models,  fields,  api,  _
from odoo.tools.safe_eval import safe_eval
from odoo.exceptions import UserError, AccessError

_logger = logging.getLogger(__name__)

class gdpr_restrict_method(models.Model):
    _name = 'gdpr.restrict_method'
    _description = "Restrict Method"
    _inherit = ['mail.thread']

    name = fields.Char()
    description = fields.Text()
    type = fields.Selection(selection=[
        ('erase', 'Erase'),
        ('hide', 'Hide'),
        ('encrypt', 'Encrypt'),
        ('pseudo', 'Pseudonymisation'),
        ('fields', 'Clear Fields'),
        ('manual', 'Manual'),
        ('code', 'Code'),
    ])
    code = fields.Text()

    def restrict_objects(self, inventory, objects):
        self.ensure_one()
        """
        Perform restriction.
        :param inventory: The inventory that the objects belong to.
        :param objects: The GDPR objects (gdpr.object) that should be restricted.
        """
        if self.type == 'encrypt':
            raise UserError(_("The restriction method 'Encrypt' is not implemented. Choose another method for inventory '%s'.") % inventory.name)

        if not objects:
            _logger.info("restrict_objects: nothing to restrict for inventory %s", inventory.name)
            return

        # A legal hold outranks retention whichever way the method is reached.
        # _get_restrict_objects() already filters held objects out of the batch,
        # but the method is also callable directly with an explicit object (a
        # test, a server action, a future caller) — and a hold that only holds
        # on one code path is not a hold.
        held = objects.filtered('legal_hold')
        if held:
            for gdpr_object in held:
                inventory._log_object_result(gdpr_object, 'skipped_hold', _(
                    "Skipped: object is under legal hold (%(reason)s). The hold is released only by a GDPR Officer.") % {
                        'reason': gdpr_object.legal_hold_reason or _('no reason stated')})
            objects = objects - held
            if not objects:
                return

        if self.type == 'erase':
            self._restrict_erase(inventory, objects)
        elif self.type == 'hide':
            self._restrict_hide(inventory, objects)
        elif self.type == 'pseudo':
            self._restrict_pseudo(inventory, objects)
        elif self.type == 'fields':
            self._restrict_fields(inventory, objects)
        elif self.type == 'manual':
            objects.write({'manual': True})
        elif self.type == 'code':
            safe_eval(inventory.restrict_code, self.get_eval_context(inventory=inventory, objects=objects), mode='exec')
        else:
            raise UserError(_("Unknown restriction method '%s'.") % self.type)

    def _restrict_erase(self, inventory, objects):
        """Erase the records through data_recycle, one GDPR object at a time."""
        recycle_model = inventory._get_recycle_model()
        for gdpr_object in objects:
            record = gdpr_object.object_id
            if not record:
                gdpr_object.restricted = True
                continue
            recycle_model.sudo()._recycle_gdpr_record(self, inventory, record)
            gdpr_object.restricted = True

    def _restrict_hide(self, inventory, objects):
        """Archive the records by setting active to False."""
        for gdpr_object in objects:
            record = gdpr_object.object_id
            if record and 'active' not in record._fields:
                raise UserError(_("Model %s cannot be hidden because it has no 'active' field.") % record._name)
        for gdpr_object in objects:
            record = gdpr_object.object_id
            if record:
                record.sudo().write({'active': False})
            gdpr_object.restricted = True

    # Sentinel: the field cannot be cleared, leave it alone.
    SKIP = object()

    # Types where False is an absence. In every other type False is a VALUE:
    # 0 in an Integer, an invalid key in a Selection, and the decision "no" in
    # a Boolean. Writing it there is not clearing, it is fabricating.
    _EMPTY_TYPES = frozenset({
        'char', 'text', 'html', 'date', 'datetime',
        'many2one', 'many2many', 'one2many', 'reference',
    })

    def _empty_value(self, field):
        """The value that means "nothing" for this field's type.

        Returns SKIP when the field cannot be cleared: anything required (the
        column does not accept NULL), a Boolean (False is a decision, not an
        absence), or a numeric type (Odoo maps False to 0 — a value).
        """
        # Required first: a required column cannot be emptied whatever its
        # type, and `res.company.name` is a required Char.
        if field.required:
            return self.SKIP
        if field.ttype in self._EMPTY_TYPES:
            return False
        if field.ttype == 'boolean':
            # False here means "no", not "unknown". Clearing a consent flag by
            # setting it False would record a refusal that never happened.
            return self.SKIP
        if field.ttype == 'selection':
            # A varchar column: False becomes NULL, which is a real absence.
            return False
        if field.ttype in ('integer', 'float', 'monetary'):
            # ALWAYS skip. Odoo maps False to 0 in a numeric column, so writing
            # it does not clear anything — it records a number that was never
            # there. There is no empty value for these types short of dropping
            # the column, so the only honest answer is to leave them alone and
            # let the officer name them in pseudo_values if they want a value.
            return self.SKIP
        return self.SKIP

    def _clearing_values(self, inventory, fields):
        """Build the write dict, and the list of fields that were skipped."""
        values, skipped = {}, []
        for field in fields:
            empty = self._empty_value(field)
            if empty is self.SKIP:
                skipped.append(field)
            else:
                values[field.name] = empty
        return values, skipped

    def _restrict_pseudo(self, inventory, objects):
        """Overwrite the configured fields on the records with the pseudo values.

        Fields that pseudo_values does not name are cleared — but only where
        False is an absence. This used to write False into every type, which
        set Integers to 0 and Selections to an invalid key.
        """
        values = safe_eval(inventory.pseudo_values, self.get_eval_context())
        unnamed = inventory.fields_ids.filtered(
            lambda f: f.name not in values)
        clearing, skipped = self._clearing_values(inventory, unnamed)
        values.update(clearing)
        if skipped:
            _logger.info(
                "pseudo: inventory %s left %s untouched (False is a value in "
                "these types, not an absence): %s",
                inventory.name, len(skipped),
                ", ".join(field.name for field in skipped))
        for gdpr_object in objects:
            record = gdpr_object.object_id
            if record:
                record.sudo().write(values)
            gdpr_object.restricted = True

    def _restrict_fields(self, inventory, objects):
        """Clear the personal data, keep the record.

        Article 17.3 and bookkeeping law require the record to be preserved;
        Article 5.1(c) forbids keeping data you do not need. This is the method
        for that middle ground — and the only one where the record survives.

        NO sudo(): erase uses it because a GDPR officer has no admin rights but
        must be able to delete. That reasoning does not extend to rewriting a
        field. If the user may not write the record, the record is reported as
        failed and a human decides — it is an access question, not a retention
        question.
        """
        values, skipped = self._clearing_values(inventory, inventory.fields_ids)
        if skipped:
            _logger.info(
                "fields: inventory %s left %s untouched: %s",
                inventory.name, len(skipped),
                ", ".join(field.name for field in skipped))
        if not values:
            _logger.warning(
                "fields: inventory %s has no field that can be cleared", inventory.name)
            return

        for gdpr_object in objects:
            record = gdpr_object.object_id
            if not record:
                gdpr_object.fields_restricted = True
                gdpr_object.fields_restricted_at = fields.Datetime.now()
                gdpr_object.fields_restricted_by = self.env.user
                continue
            record.write(values)
            gdpr_object.write({
                'fields_restricted': True,
                'fields_restricted_at': fields.Datetime.now(),
                'fields_restricted_by': self.env.user.id,
            })

    @api.model
    def get_eval_context(self, **kw):
        context = {
            # python libs
            'time': time,
            'datetime': datetime,
            'dateutil': relativedelta,

            # orm
            'env': self.env,
        }
        context.update(kw)
        return context
