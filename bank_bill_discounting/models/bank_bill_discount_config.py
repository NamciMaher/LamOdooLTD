from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class BankBillDiscountConfig(models.Model):
    _name = 'bank.bill.discount.config'
    _description = 'Bank Bill Discounting Configuration'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    company_partner_id = fields.Many2one(related='company_id.partner_id')
    bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Company Bank Account',
        check_company=True,
        domain="[('partner_id', '=', company_partner_id)]",
        help='Default company bank account proposed on a new Remise Effets.',
    )
    bank_id = fields.Many2one(related='bank_account_id.bank_id')
    account_number = fields.Char(related='bank_account_id.acc_number')
    account_holder = fields.Char(related='bank_account_id.acc_holder_name')
    maturity_lead_time = fields.Integer(
        string='Maturity Lead Time',
        default=0,
        help='Number of days added to the customer payment date to fill an empty maturity date '
             'when a discounting request is created. A payment dated 15/10/2026 with a lead time '
             'of 3 days gets 18/10/2026.',
    )
    maturity_activity_user_ids = fields.Many2many(
        'res.users',
        'bank_bill_discount_config_activity_user_rel',
        'config_id',
        'user_id',
        string='Maturity To-Do Recipients',
        domain="[('share', '=', False)]",
        help='Internal users who receive a to-do when a discounted bill reaches its maturity date. '
             'If empty, Bank Bill Discounting managers of the company are notified.',
    )

    _company_uniq = models.Constraint(
        'unique(company_id)',
        'Only one bank bill discounting configuration is allowed per company.',
    )
    _maturity_lead_time_positive = models.Constraint(
        'CHECK(maturity_lead_time >= 0)',
        'The maturity lead time cannot be negative.',
    )

    @api.model
    def action_open_configuration(self):
        if not self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager'):
            raise AccessError(_('Only a Bank Bill Discounting manager can configure bank bill discounting.'))
        config = self.search([('company_id', '=', self.env.company.id)], limit=1)
        if not config:
            config = self.create({'company_id': self.env.company.id})
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bank Bill Discounting'),
            'res_model': self._name,
            'view_mode': 'form',
            'res_id': config.id,
            'target': 'current',
        }
