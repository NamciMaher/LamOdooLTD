from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class BankBillDiscountRequestWizard(models.TransientModel):
    _name = 'bank.bill.discount.request.wizard'
    _description = 'Create Bank Bill Discounting Request'

    payment_ids = fields.Many2many(
        'account.payment',
        string='Customer Payments',
        required=True,
    )
    date = fields.Date(required=True, default=fields.Date.context_today)
    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
    )
    company_partner_id = fields.Many2one(related='company_id.partner_id')
    currency_id = fields.Many2one(
        'res.currency',
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Bank Account',
        domain="[('partner_id', '=', company_partner_id)]",
        required=True,
    )
    bank_id = fields.Many2one('res.bank', string='Bank', required=True)
    notes = fields.Text()

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get('active_model') == 'account.payment':
            payments = self.env['account.payment'].browse(self.env.context.get('active_ids'))
            values['payment_ids'] = [fields.Command.set(payments.ids)]
            companies = payments.company_id
            if len(companies) == 1:
                values['company_id'] = companies.id
                values['currency_id'] = companies.currency_id.id
        company = self.env['res.company'].browse(values.get('company_id')) or self.env.company
        config = self.env['bank.bill.discount.config'].search([
            ('company_id', '=', company.id),
            ('bank_account_id', '!=', False),
        ], limit=1)
        if config:
            values.setdefault('bank_account_id', config.bank_account_id.id)
            if config.bank_id:
                values.setdefault('bank_id', config.bank_id.id)
        if self.env.context.get('active_model') == 'account.payment':
            self._fill_missing_maturity_dates(
                self.env['account.payment'].browse(self.env.context.get('active_ids'))
            )
        return values

    @api.onchange('bank_account_id')
    def _onchange_bank_account_id(self):
        if self.bank_account_id.bank_id:
            self.bank_id = self.bank_account_id.bank_id

    def _fill_missing_maturity_dates(self, payments):
        """Propose a maturity date from the payment date and the configured lead time.

        A date already stored on the payment is left as it is.
        """
        payments = payments.filtered(lambda payment: not payment.maturity_date and payment.date)
        if not payments:
            return
        lead_by_company = {
            config.company_id.id: config.maturity_lead_time
            for config in self.env['bank.bill.discount.config'].search([
                ('company_id', 'in', payments.company_id.ids),
            ])
        }
        for payment in payments:
            lead = lead_by_company.get(payment.company_id.id, 0) or 0
            payment.maturity_date = payment.date + timedelta(days=lead)

    def action_create_request(self):
        self.ensure_one()
        if not self.payment_ids:
            raise UserError(_('Select at least one customer payment.'))
        self._fill_missing_maturity_dates(self.payment_ids)
        request = self.env['bank.bill.discount.request'].create({
            'date': self.date,
            'company_id': self.company_id.id,
            'currency_id': self.currency_id.id,
            'bank_account_id': self.bank_account_id.id,
            'bank_id': self.bank_id.id,
            'notes': self.notes,
            'is_discounted': True,
            'state': 'draft',
            'line_ids': [fields.Command.create({'payment_id': payment.id}) for payment in self.payment_ids],
        })
        return {
            'type': 'ir.actions.act_window',
            'name': _('Discounting Request'),
            'res_model': 'bank.bill.discount.request',
            'res_id': request.id,
            'view_mode': 'form',
            'target': 'current',
        }
