from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    clc_include_uninvoiced_orders = fields.Boolean(
        related='company_id.clc_include_uninvoiced_orders',
        readonly=False,
    )
