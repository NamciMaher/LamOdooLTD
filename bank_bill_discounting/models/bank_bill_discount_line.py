from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class BankBillDiscountLine(models.Model):
    _name = 'bank.bill.discount.line'
    _description = 'Bank Bill Discounting Line'
    _order = 'sequence, id'
    _check_company_auto = True

    sequence = fields.Integer(default=10)
    request_id = fields.Many2one(
        'bank.bill.discount.request',
        string='Discounting Request',
        required=True,
        ondelete='cascade',
        index=True,
    )
    request_state = fields.Selection(related='request_id.state', store=True, index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='payment_id.currency_id', store=True)
    payment_id = fields.Many2one(
        'account.payment',
        string='Customer Payment',
        required=True,
        ondelete='restrict',
        index=True,
        check_company=True,
    )
    partner_id = fields.Many2one(related='payment_id.partner_id', store=True)
    drawee_bank_id = fields.Many2one(related='payment_id.drawee_bank_id', store=True)
    drawee_agency = fields.Char(related='payment_id.drawee_agency', store=True, readonly=False)
    maturity_date = fields.Date(related='payment_id.maturity_date', store=True, readonly=False)
    bill_number = fields.Char(string='Traite', related='payment_id.memo', store=True, readonly=False)
    amount = fields.Monetary(related='payment_id.amount', store=True, readonly=False, currency_field='currency_id')
    is_discounted = fields.Boolean(related='payment_id.is_discounted', readonly=False)
    discount_status = fields.Selection(
        selection=[
            ('in_progress', 'In Progress'),
            ('validated', 'Validated'),
            ('rejected', 'Rejected'),
            ('cancelled', 'Cancelled'),
        ],
        string='Discount Status',
        required=True,
        default='in_progress',
        index=True,
    )
    is_discount_manager = fields.Boolean(compute='_compute_is_discount_manager')

    @api.depends_context('uid')
    def _compute_is_discount_manager(self):
        is_manager = self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager')
        for line in self:
            line.is_discount_manager = is_manager

    def init(self):
        self.env.cr.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS bank_bill_discount_line_active_payment_idx
            ON bank_bill_discount_line (payment_id)
            WHERE request_state IS DISTINCT FROM 'cancelled'
        """)

    @api.model_create_multi
    def create(self, vals_list):
        self.env['bank.bill.discount.request']._check_accountant()
        payment_ids = []
        for vals in vals_list:
            if not vals.get('payment_id'):
                raise UserError(_('Each discounting line needs a customer payment.'))
            if not vals.get('request_id'):
                raise UserError(_('Each discounting line needs a discounting request.'))
            vals['discount_status'] = 'in_progress'
            payment_ids.append(vals['payment_id'])
        requests = self.env['bank.bill.discount.request'].browse({
            vals['request_id'] for vals in vals_list
        })
        if not self.env.context.get('bbd_creating_request') and any(request.state != 'draft' for request in requests):
            raise UserError(_('Payments can be added only while the discounting request is draft.'))
        if len(payment_ids) != len(set(payment_ids)):
            raise UserError(_('The same payment cannot be added twice to a discounting request.'))
        payments = self.env['account.payment'].browse(payment_ids)
        payments._lock_for_discount()
        self._raise_if_already_assigned(payments)
        lines = super().create(vals_list)
        for request in lines.request_id:
            request_lines = lines.filtered(lambda line: line.request_id == request)
            request_lines.payment_id._check_discount_eligible(request)
        lines._link_payments()
        return lines

    def write(self, vals):
        if 'payment_id' in vals:
            raise UserError(_('Replace a line instead of changing its customer payment.'))
        editable_while_draft = {'maturity_date', 'bill_number', 'amount', 'drawee_agency'}
        if editable_while_draft & set(vals) and any(line.request_state != 'draft' for line in self):
            raise UserError(_('Payment lines can be changed only while the discounting request is draft.'))
        if 'discount_status' in vals and not self.env.context.get('bbd_skip_payment_sync'):
            if any(line.request_state == 'cancelled' for line in self):
                raise UserError(_('The discount status of a cancelled request is locked.'))
            self.env['bank.bill.discount.request']._check_manager()
        res = super().write(vals)
        if 'discount_status' in vals and not self.env.context.get('bbd_skip_payment_sync'):
            for line in self:
                line.payment_id.sudo().with_context(bbd_skip_line_sync=True).write({
                    'discount_status': line.discount_status,
                })
        return res

    def unlink(self):
        if any(line.request_state == 'confirmed' for line in self):
            raise UserError(_('Payment lines of a validated request cannot be removed.'))
        if not self.env.su:
            protected = self.filtered(lambda line: line.request_state == 'cancelled')
            if protected and not self.env.user.has_group('bank_bill_discounting.group_bank_bill_discount_manager'):
                raise AccessError(_('Only a Bank Bill Discounting manager can remove lines from a cancelled request.'))
        active = self.filtered(lambda line: line.request_state != 'cancelled')
        payments = active.payment_id.filtered(lambda payment: payment.discount_request_id in active.request_id)
        res = super().unlink()
        if payments:
            payments.sudo().with_context(bbd_skip_line_sync=True).write({
                'is_discounted': False,
                'discount_status': False,
                'discount_request_id': False,
            })
        return res

    @api.model
    def _raise_if_already_assigned(self, payments, current_request=None):
        domain = [
            ('payment_id', 'in', payments.ids),
            ('request_state', '!=', 'cancelled'),
        ]
        if current_request:
            domain.append(('request_id', '!=', current_request.id))
        existing = self.sudo().search(domain)
        if existing:
            details = ', '.join(
                '%s (%s)' % (line.payment_id.display_name, line.request_id.name)
                for line in existing
            )
            raise UserError(_(
                'A payment can belong to only one active discounting request: %(details)s',
                details=details,
            ))

    def _link_payments(self):
        for line in self:
            line.payment_id.sudo().with_context(bbd_skip_line_sync=True).write({
                'is_discounted': True,
                'discount_status': 'in_progress',
                'discount_request_id': line.request_id.id,
            })
