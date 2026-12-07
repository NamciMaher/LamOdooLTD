from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain

CLC_MANAGER_GROUP = 'customer_limit_credit.group_credit_limit_manager'
CLC_PROTECTED_FIELDS = ('clc_credit_limit_active', 'clc_credit_limit')


class ResPartner(models.Model):
    _inherit = 'res.partner'

    clc_currency_id = fields.Many2one(
        'res.currency',
        string="Credit Limit Currency",
        compute='_compute_clc_currency_id',
    )
    clc_credit_limit_active = fields.Boolean(
        string="Credit Limit Control",
        company_dependent=True,
        copy=False,
        help="Enable the credit limit control for this customer: quotations "
             "exceeding the limit cannot be confirmed.",
    )
    # Odoo does not allow company dependent Monetary fields: the amount is a
    # Float expressed in the company currency (see clc_currency_id).
    clc_credit_limit = fields.Float(
        string="Customer Credit Limit",
        company_dependent=True,
        copy=False,
        digits='Account',
        help="Maximum open balance allowed for this customer, in company currency.",
    )
    clc_commercial_limit_active = fields.Boolean(
        string="Credit Limit Control (Company)",
        related='commercial_partner_id.clc_credit_limit_active',
    )
    clc_commercial_credit_limit = fields.Float(
        string="Credit Limit (Company)",
        related='commercial_partner_id.clc_credit_limit',
    )
    clc_open_balance = fields.Monetary(
        string="Open Balance",
        compute='_compute_clc_credit_amounts',
        currency_field='clc_currency_id',
        help="Sum of the amounts of posted customer invoices and credit notes of "
             "the commercial partner that are not paid yet, in company currency. "
             "Payments not yet matched with a bank statement (In Payment) are "
             "still counted. An amount settled by a payment linked to a bank bill "
             "discounting request stays in the balance until that payment's "
             "discount status is Validated.",
    )
    clc_available_credit = fields.Monetary(
        string="Available Credit",
        compute='_compute_clc_credit_amounts',
        currency_field='clc_currency_id',
        help="Credit limit minus open balance (negative when the limit is exceeded).",
    )
    clc_over_limit = fields.Boolean(
        string="Over Credit Limit",
        compute='_compute_clc_credit_amounts',
        search='_search_clc_over_limit',
    )

    @api.constrains('clc_credit_limit', 'clc_credit_limit_active')
    def _check_clc_credit_limit(self):
        for partner in self:
            if partner.clc_credit_limit < 0:
                raise ValidationError(self.env._("The credit limit must be positive or zero."))
            is_child = partner.commercial_partner_id != partner
            if is_child and (partner.clc_credit_limit_active or partner.clc_credit_limit):
                raise ValidationError(self.env._(
                    "The credit limit of %(contact)s must be set on its company %(company)s.",
                    contact=partner.display_name,
                    company=partner.commercial_partner_id.display_name,
                ))

    @api.depends_context('company')
    def _compute_clc_currency_id(self):
        self.clc_currency_id = self.env.company.currency_id

    @api.depends(
        'commercial_partner_id',
        'commercial_partner_id.clc_credit_limit',
        'commercial_partner_id.clc_credit_limit_active',
    )
    @api.depends_context('company')
    def _compute_clc_credit_amounts(self):
        company = self.env.company
        balances = self._clc_get_open_balances(company)
        for partner in self:
            commercial = partner.commercial_partner_id
            balance = balances.get(commercial._origin.id, 0.0)
            available = commercial.clc_credit_limit - balance
            partner.clc_open_balance = balance
            partner.clc_available_credit = available
            partner.clc_over_limit = (
                commercial.clc_credit_limit_active
                and company.currency_id.compare_amounts(available, 0.0) < 0
            )

    def _search_clc_over_limit(self, operator, value):
        if operator != 'in':
            return NotImplemented
        if True in value and False in value:
            return Domain.TRUE
        candidates = self.sudo().search([('clc_credit_limit_active', '=', True)])
        over_limit = candidates.commercial_partner_id.filtered('clc_over_limit')
        domain = Domain('commercial_partner_id', 'in', over_limit.ids)
        return domain if True in value else ~domain

    def _clc_get_open_balances(self, company):
        """Compute the open balance of the commercial partners of ``self``.

        The balance is the sum of ``amount_residual_signed`` (company currency,
        negative for credit notes) of the posted customer invoices and credit
        notes of ``company`` that are not fully paid, plus the amounts settled
        by payments not yet matched with a bank statement: an invoice only
        releases credit once its payment state is ``paid``, not ``in_payment``.
        A payment linked to a bank bill discounting request is the other
        exception: the amount it settled stays open until its discount status
        is Validated. Other payments are not inspected. When enabled on the
        company, the not yet invoiced part of confirmed sales orders is added.

        Invoices are read with ``sudo()`` so that the balance includes every
        invoice of the customer whatever the access rights of the current user;
        only aggregated amounts are returned.

        :param company: ``res.company`` record the balance is computed for
        :return: dict ``{commercial_partner_id: open balance}``
        :rtype: dict
        """
        partner_ids = self.commercial_partner_id._origin.ids
        balances = dict.fromkeys(partner_ids, 0.0)
        if not partner_ids:
            return balances

        move_groups = self.env['account.move'].sudo()._read_group(
            domain=[
                ('commercial_partner_id', 'in', partner_ids),
                ('move_type', 'in', ('out_invoice', 'out_refund')),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ('not_paid', 'partial', 'in_payment')),
                ('company_id', '=', company.id),
            ],
            groupby=['commercial_partner_id'],
            aggregates=['amount_residual_signed:sum'],
        )
        for partner, amount in move_groups:
            balances[partner.id] += amount

        # Receivable line of the document, counterpart line, document type, sign.
        for document_side, payment_side, move_type, sign in (
            ('debit_move_id', 'credit_move_id', 'out_invoice', 1),
            ('credit_move_id', 'debit_move_id', 'out_refund', -1),
        ):
            unmatched_groups = self.env['account.partial.reconcile'].sudo()._read_group(
                domain=[
                    (f'{document_side}.move_id.commercial_partner_id', 'in', partner_ids),
                    (f'{document_side}.move_id.move_type', '=', move_type),
                    (f'{document_side}.move_id.state', '=', 'posted'),
                    (f'{document_side}.account_id.account_type', '=', 'asset_receivable'),
                    (f'{payment_side}.move_id.origin_payment_id', '!=', False),
                    (f'{payment_side}.move_id.origin_payment_id.is_matched', '=', False),
                    ('company_id', '=', company.id),
                ],
                groupby=[document_side],
                aggregates=['amount:sum'],
            )
            for line, amount in unmatched_groups:
                balances[line.move_id.commercial_partner_id.id] += sign * amount

        self._clc_add_unvalidated_discount_amounts(balances, partner_ids, company)

        if company.clc_include_uninvoiced_orders:
            orders = self.env['sale.order'].sudo().search([
                ('partner_id.commercial_partner_id', 'in', partner_ids),
                ('state', '=', 'sale'),
                ('invoice_status', 'in', ('to invoice', 'no')),
                ('company_id', '=', company.id),
            ])
            today = fields.Date.context_today(self)
            for order in orders:
                balances[order.partner_id.commercial_partner_id.id] += order.currency_id._convert(
                    order.amount_to_invoice,
                    company.currency_id,
                    company,
                    fields.Date.to_date(order.date_order) or today,
                )
        return balances

    def _clc_add_unvalidated_discount_amounts(self, balances, partner_ids, company):
        """Keep invoice amounts settled by a discounted bill in the open balance.

        Only payments linked to a discounting request are considered. While the
        discount status is not Validated, the customer has not really paid.
        Amounts already counted because the payment is not matched with a bank
        statement are left to that rule, so they are not added a second time.
        """
        payment_fields = self.env['account.payment']._fields
        if 'discount_request_id' not in payment_fields or 'discount_status' not in payment_fields:
            return
        for document_side, payment_side, move_type, sign in (
            ('debit_move_id', 'credit_move_id', 'out_invoice', 1),
            ('credit_move_id', 'debit_move_id', 'out_refund', -1),
        ):
            payment = f'{payment_side}.move_id.origin_payment_id'
            groups = self.env['account.partial.reconcile'].sudo()._read_group(
                domain=[
                    (f'{document_side}.move_id.commercial_partner_id', 'in', partner_ids),
                    (f'{document_side}.move_id.move_type', '=', move_type),
                    (f'{document_side}.move_id.state', '=', 'posted'),
                    (f'{document_side}.account_id.account_type', '=', 'asset_receivable'),
                    (f'{payment}.discount_request_id', '!=', False),
                    (f'{payment}.discount_status', '!=', 'validated'),
                    (f'{payment}.is_matched', '=', True),
                    ('company_id', '=', company.id),
                ],
                groupby=[document_side],
                aggregates=['amount:sum'],
            )
            for line, amount in groups:
                balances[line.move_id.commercial_partner_id.id] += sign * amount

    def _clc_check_manager_access(self):
        """Raise if the current user is not allowed to change credit limits."""
        if not (self.env.su or self.env.user.has_group(CLC_MANAGER_GROUP)):
            raise AccessError(self.env._("Only Credit Limit Managers can modify customer credit limits."))

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get(fname) for vals in vals_list for fname in CLC_PROTECTED_FIELDS):
            self._clc_check_manager_access()
        return super().create(vals_list)

    def write(self, vals):
        protected = [fname for fname in CLC_PROTECTED_FIELDS if fname in vals]
        if protected and any(partner[fname] != vals[fname] for partner in self for fname in protected):
            self._clc_check_manager_access()
        return super().write(vals)
