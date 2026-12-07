from odoo import SUPERUSER_ID, _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_date


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    commercial_partner_id = fields.Many2one(related='partner_id.commercial_partner_id')
    drawee_bank_account_id = fields.Many2one(
        'res.partner.bank',
        string='Drawee Bank Account',
        check_company=True,
        tracking=True,
        domain="[('partner_id', 'child_of', commercial_partner_id)]",
        help='Customer bank account of the drawee. The bank and agency printed on the remise come from this account.',
    )
    drawee_bank_id = fields.Many2one(
        'res.bank',
        string='Drawee Bank',
        related='drawee_bank_account_id.bank_id',
        store=True,
    )
    drawee_agency = fields.Char(
        string='Drawee Agency',
        related='drawee_bank_account_id.agency',
        store=True,
        readonly=False,
    )
    maturity_date = fields.Date(
        string='Maturity Date',
        tracking=True,
        help='Due date of the bill of exchange (date d\'échéance).',
    )
    bill_number = fields.Char(
        string='Traite',
        related='memo',
        readonly=False,
        help='Number of the bill of exchange. This is the customer payment memo.',
    )
    is_discounted = fields.Boolean(
        string='Discount',
        copy=False,
        tracking=True,
    )
    discount_status = fields.Selection(
        selection=[
            ('in_progress', 'In Progress'),
            ('validated', 'Validated'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='Discount Status',
        copy=False,
        tracking=True,
        index=True,
    )
    discount_request_id = fields.Many2one(
        'bank.bill.discount.request',
        string='Discounting Request',
        copy=False,
        index=True,
        ondelete='set null',
        check_company=True,
    )
    discount_request_name = fields.Char(related='discount_request_id.name')
    discount_line_ids = fields.One2many(
        'bank.bill.discount.line',
        'payment_id',
        string='Discounting Lines',
    )
    is_discount_manager = fields.Boolean(compute='_compute_is_discount_manager')

    @api.depends_context('uid')
    def _compute_is_discount_manager(self):
        is_manager = self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager')
        for payment in self:
            payment.is_discount_manager = is_manager

    @api.onchange('partner_id')
    def _onchange_partner_id_drawee_bank(self):
        banks = self.partner_id.commercial_partner_id.bank_ids
        if self.drawee_bank_account_id not in banks:
            self.drawee_bank_account_id = banks[:1] if len(banks) == 1 else False

    @api.constrains('drawee_bank_account_id', 'partner_id')
    def _check_drawee_bank_belongs_to_customer(self):
        for payment in self:
            bank_account = payment.drawee_bank_account_id
            if not bank_account or not payment.partner_id:
                continue
            if bank_account.partner_id.commercial_partner_id != payment.partner_id.commercial_partner_id:
                raise ValidationError(_(
                    'The drawee bank account of %(payment)s must belong to the customer.',
                    payment=payment.display_name,
                ))

    def _lock_for_discount(self):
        if not self:
            return
        self.flush_recordset()
        self.env.cr.execute(
            'SELECT id FROM account_payment WHERE id IN %s ORDER BY id FOR UPDATE',
            [tuple(self.ids)],
        )

    def write(self, vals):
        protected = {'is_discounted', 'discount_status', 'discount_request_id'} & set(vals)
        if protected and not self.env.su and not self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager'):
            raise AccessError(_('Only a Bank Bill Discounting manager can change the discount status of a payment.'))
        res = super().write(vals)
        if 'discount_status' in vals and not self.env.context.get('bbd_skip_line_sync'):
            lines = self.env['bank.bill.discount.line'].sudo().search([
                ('payment_id', 'in', self.ids),
                ('request_state', '!=', 'cancelled'),
            ])
            if lines:
                lines.with_context(bbd_skip_payment_sync=True).write({
                    'discount_status': vals['discount_status'],
                })
        return res

    def action_open_discount_request_wizard(self):
        self._check_discount_creator()
        if not self:
            raise UserError(_('Select at least one customer payment.'))
        return {
            'type': 'ir.actions.act_window',
            'name': _('Create Discounting Request'),
            'res_model': 'bank.bill.discount.request.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'active_model': 'account.payment',
                'active_ids': self.ids,
            },
        }

    def _check_discount_creator(self):
        user = self.env.user
        if user.has_group('bank_bill_discounting.group_bank_bill_discount_user'):
            return
        raise AccessError(_('You are not allowed to create a bank bill discounting request.'))

    def _check_discount_eligible(self, request):
        """Validate that these payments can be placed on ``request``.

        Does not read or write accounting state, reconciliation, or journal entries.
        """
        errors = []
        for payment in self:
            label = payment.display_name
            if payment.company_id != request.company_id:
                errors.append(_('%s belongs to another company.', label))
            if payment.payment_type != 'inbound' or payment.partner_type != 'customer':
                errors.append(_('%s is not a customer receipt.', label))
            if payment.state in ('canceled', 'rejected'):
                errors.append(_('%s is cancelled or rejected in accounting and cannot be discounted.', label))
            if not payment.partner_id:
                errors.append(_('%s has no customer.', label))
            if not payment.amount:
                errors.append(_('%s has no amount.', label))
            if payment.currency_id != request.currency_id:
                errors.append(_(
                    '%(payment)s uses %(currency)s, while the request uses %(request_currency)s.',
                    payment=label,
                    currency=payment.currency_id.name,
                    request_currency=request.currency_id.name,
                ))
            if not payment.maturity_date:
                errors.append(_('%s has no maturity date.', label))
            if not (payment.bill_number or '').strip():
                errors.append(_('%s has no bill number.', label))
            if not payment.drawee_bank_account_id or not payment.drawee_bank_id:
                errors.append(_(
                    '%s has no drawee bank. Select the customer bank account and set its bank.',
                    label,
                ))
            elif not (payment.drawee_agency or '').strip():
                errors.append(_(
                    '%s has no drawee agency. Set the agency on the customer bank account.',
                    label,
                ))
        if errors:
            raise UserError('\n'.join(errors))

    @api.model
    def _cron_discount_maturity_activities(self):
        """Remind accountants to confirm matured bills with the bank.

        The discount status is left unchanged. A manager sets it manually
        after checking whether the traite was entered at the bank.
        """
        today = fields.Date.context_today(self)
        payments = self.search([
            ('discount_status', '=', 'in_progress'),
            ('maturity_date', '!=', False),
            ('maturity_date', '<=', today),
        ])
        activity_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if not activity_type:
            return
        for payment in payments:
            users = payment._get_discount_maturity_activity_users()
            if not users:
                continue
            summary = payment._discount_maturity_activity_summary()
            existing_users = self.env['mail.activity'].search([
                ('res_model', '=', 'account.payment'),
                ('res_id', '=', payment.id),
                ('activity_type_id', '=', activity_type.id),
                ('user_id', 'in', users.ids),
                ('summary', '=', summary),
            ]).user_id
            for user in users - existing_users:
                payment.activity_schedule(
                    'mail.mail_activity_data_todo',
                    date_deadline=today,
                    summary=summary,
                    note=payment._discount_maturity_activity_note(),
                    user_id=user.id,
                )

    def _discount_maturity_activity_summary(self):
        self.ensure_one()
        return _('Confirm bill %(bill)s with the bank', bill=self.bill_number or self.display_name)

    def _discount_maturity_activity_note(self):
        self.ensure_one()
        return _(
            '<p>Bill %(bill)s for %(customer)s reached its maturity date on %(maturity)s.</p>'
            '<p>Check with the bank whether the traite has been entered, then update the discount status manually.</p>',
            bill=self.bill_number or self.display_name,
            customer=self.partner_id.display_name,
            maturity=format_date(self.env, self.maturity_date),
        )

    def _get_discount_maturity_activity_users(self):
        self.ensure_one()
        config = self.env['bank.bill.discount.config'].sudo().search([
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        users = config.maturity_activity_user_ids
        if not users:
            users = self.env.ref('bank_bill_discounting.group_bank_bill_discount_manager').all_user_ids
        return users.filtered(
            lambda user: user.active
            and not user.share
            and user.id != SUPERUSER_ID
            and self.company_id in user.company_ids
        )
