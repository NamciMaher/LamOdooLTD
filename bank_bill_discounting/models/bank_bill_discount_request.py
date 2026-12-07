from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class BankBillDiscountRequest(models.Model):
    _name = 'bank.bill.discount.request'
    _description = 'Bank Bill Discounting Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(
        string='Reference',
        copy=False,
        readonly=True,
        index=True,
        tracking=True,
    )
    date = fields.Date(
        string='Request Date',
        required=True,
        default=fields.Date.context_today,
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('cancelled', 'Cancelled'),
        ],
        string='Status',
        required=True,
        default='draft',
        copy=False,
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        'res.company',
        required=True,
        default=lambda self: self.env.company,
        index=True,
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
        check_company=True,
        domain="[('partner_id', '=', company_partner_id)]",
        tracking=True,
    )
    bank_id = fields.Many2one(
        'res.bank',
        string='Bank',
        tracking=True,
        help='Bank receiving the bills for discounting.',
    )
    account_number = fields.Char(
        string='Account Number',
        related='bank_account_id.acc_number',
        store=True,
    )
    account_holder = fields.Char(
        string='Account Holder',
        related='bank_account_id.acc_holder_name',
        store=True,
    )
    is_discounted = fields.Boolean(
        string='Discount',
        default=True,
        help='Printed as A l\'escompte on the Remise Effets.',
    )
    line_ids = fields.One2many(
        'bank.bill.discount.line',
        'request_id',
        string='Payment Lines',
        copy=False,
    )
    total_amount = fields.Monetary(
        string='Total Amount',
        compute='_compute_total_amount',
        store=True,
        currency_field='currency_id',
    )
    notes = fields.Text()
    is_discount_manager = fields.Boolean(compute='_compute_is_discount_manager')

    _name_company_uniq = models.Constraint(
        'unique(name, company_id)',
        'The discounting request reference must be unique per company.',
    )

    @api.depends('line_ids.amount')
    def _compute_total_amount(self):
        for request in self:
            request.total_amount = sum(request.line_ids.mapped('amount'))

    @api.depends_context('uid')
    def _compute_is_discount_manager(self):
        is_manager = self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager')
        for request in self:
            request.is_discount_manager = is_manager

    @api.onchange('bank_account_id')
    def _onchange_bank_account_id(self):
        if self.bank_account_id and self.bank_account_id.bank_id:
            self.bank_id = self.bank_account_id.bank_id

    @api.model_create_multi
    def create(self, vals_list):
        self._check_accountant()
        for vals in vals_list:
            if vals.get('name') in (False, '/', 'New', None):
                vals.pop('name', None)
            if not vals.get('name'):
                company = self.env['res.company'].browse(vals['company_id']) if vals.get('company_id') else self.env.company
                sequence_date = vals.get('date') or fields.Date.context_today(self)
                vals['name'] = self.with_company(company)._next_reference(sequence_date)
        requests = super(BankBillDiscountRequest, self.with_context(bbd_creating_request=True)).create(vals_list)
        requests.filtered(lambda request: request.state == 'confirmed')._validate_ready()
        return requests

    def write(self, vals):
        new_state = vals.get('state')
        if new_state == 'confirmed':
            self._check_accountant()
            self._validate_ready()
        elif new_state == 'cancelled':
            self._check_manager()
        elif new_state:
            raise UserError(_('Use Validate or Cancel to change the request status.'))
        if not self.env.su and any(request.state == 'cancelled' for request in self):
            protected = {'date', 'bank_id', 'bank_account_id', 'line_ids', 'is_discounted', 'currency_id', 'company_id', 'name', 'state'}
            if protected & set(vals):
                raise UserError(_('A cancelled discounting request cannot be modified.'))
        res = super().write(vals)
        if new_state == 'cancelled':
            self._release_payments()
        return res

    @api.model
    def _next_reference(self, sequence_date):
        reference = self.env['ir.sequence'].next_by_code(
            'bank.bill.discount.request',
            sequence_date=sequence_date,
        )
        if not reference:
            raise UserError(_('The sequence for bank bill discounting requests is missing.'))
        return reference

    def _check_accountant(self):
        if self.env.su:
            return
        user = self.env.user
        if user.has_group('bank_bill_discounting.group_bank_bill_discount_user'):
            return
        raise AccessError(_('You are not allowed to create or confirm a bank bill discounting request.'))

    def _check_manager(self):
        if self.env.su:
            return
        if not self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager'):
            raise AccessError(_('Only a Bank Bill Discounting manager can cancel a request or change a discount status.'))

    def _validate_ready(self):
        for request in self:
            if not request.line_ids:
                raise UserError(_('Select at least one customer payment.'))
            if not request.bank_account_id or not (request.account_number or '').strip():
                raise UserError(_('Select the company bank account. Its account number is printed on the remise.'))
            if not request.bank_id:
                raise UserError(_('Select the bank receiving the bills.'))
            if not (request.account_holder or '').strip():
                raise UserError(_(
                    'The company bank account has no account holder. Set it on the bank account before confirming the remise.'
                ))
            request.line_ids.payment_id._check_discount_eligible(request)

    def _release_payments(self):
        for request in self:
            lines = request.line_ids
            lines.sudo().with_context(bbd_skip_payment_sync=True).write({'discount_status': 'cancelled'})
            payments = lines.payment_id.filtered(lambda payment: payment.discount_request_id == request)
            payments.sudo().with_context(bbd_skip_line_sync=True).write({
                'is_discounted': False,
                'discount_status': 'cancelled',
                'discount_request_id': False,
            })

    def action_confirm(self):
        self._check_accountant()
        drafts = self.filtered(lambda request: request.state == 'draft')
        if self - drafts:
            raise UserError(_('Only a draft request can be validated.'))
        drafts.write({'state': 'confirmed'})
        return True

    def action_cancel(self):
        self._check_manager()
        if any(request.state == 'cancelled' for request in self):
            raise UserError(_('This request is already cancelled.'))
        self.write({'state': 'cancelled'})
        return True

    def action_print_remise(self):
        self.ensure_one()
        self._validate_ready()
        return self.env.ref('bank_bill_discounting.action_report_remise_effets').report_action(self)
