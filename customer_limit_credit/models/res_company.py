from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    clc_include_uninvoiced_orders = fields.Boolean(
        string="Include Uninvoiced Orders in Credit Balance",
        help="Add the not yet invoiced part of confirmed sales orders "
             "to the customer open balance used for the credit limit.",
    )
