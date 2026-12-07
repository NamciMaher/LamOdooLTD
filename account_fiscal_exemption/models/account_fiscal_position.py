from odoo import fields, models


class AccountFiscalPosition(models.Model):
    _inherit = 'account.fiscal.position'

    is_exoneration = fields.Boolean(
        string="Exonération fiscale",
        help="Cochez cette case si cette position fiscale correspond à une exonération. "
             "Une attestation valide sera alors exigée sur le contact à la validation "
             "des factures clients.",
    )
