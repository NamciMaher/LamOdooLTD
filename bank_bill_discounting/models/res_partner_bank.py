from odoo import fields, models


class ResPartnerBank(models.Model):
    _inherit = 'res.partner.bank'

    agency = fields.Char(
        string='Agency',
        help='Branch or agency of this bank account. '
             'For a customer account it is printed as Agence de tiré on the Remise Effets.',
    )
