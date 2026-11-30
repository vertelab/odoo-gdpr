from odoo import fields, models


class GdprAccessResponse(models.Model):
    """The Article 15 response points at the request it answers.

    The field lives here, not in gdpr_inventory: gdpr.access.request is owned
    by this module, and gdpr_inventory cannot declare a relation to a model
    from a module that depends on it. Declared there, Odoo degraded the comodel
    to `_unknown` and the degradation leaked into every database loaded by the
    same process. The base module keeps the response itself; the link is the
    portal's.
    """

    _inherit = 'gdpr.access.response'

    request_id = fields.Many2one(
        'gdpr.access.request', string='Access Request', ondelete='cascade')
