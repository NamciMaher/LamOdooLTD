from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount

from .res_partner import CLC_MANAGER_GROUP

CLC_COMPUTED_FIELDS = [
    'clc_credit_limit_active',
    'clc_credit_limit',
    'clc_open_balance',
    'clc_available_credit',
    'clc_order_amount',
    'clc_available_after_order',
    'clc_excess_amount',
    'clc_limit_exceeded',
]


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    clc_company_currency_id = fields.Many2one(
        related='company_id.currency_id',
        string="Company Currency",
    )
    clc_credit_limit_active = fields.Boolean(
        string="Credit Limit Control",
        compute='_compute_clc_credit_info',
    )
    clc_credit_limit = fields.Monetary(
        string="Credit Limit",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
    )
    clc_open_balance = fields.Monetary(
        string="Credit Used",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
    )
    clc_available_credit = fields.Monetary(
        string="Available Credit",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
        help="Credit limit minus open balance, before this order.",
    )
    clc_order_amount = fields.Monetary(
        string="Order Amount (Company Currency)",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
    )
    clc_available_after_order = fields.Monetary(
        string="Available After Order",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
        help="Available credit once this quotation is confirmed.",
    )
    clc_excess_amount = fields.Monetary(
        string="Credit Limit Excess",
        compute='_compute_clc_credit_info',
        currency_field='clc_company_currency_id',
    )
    clc_limit_exceeded = fields.Boolean(
        string="Credit Limit Exceeded",
        compute='_compute_clc_credit_info',
    )

    @api.depends('partner_id', 'amount_total', 'currency_id', 'date_order', 'state', 'company_id')
    def _compute_clc_credit_info(self):
        today = fields.Date.context_today(self)
        for company, orders in self.grouped('company_id').items():
            company = company or self.env.company
            company_currency = company.currency_id
            balances = orders.partner_id.with_company(company)._clc_get_open_balances(company)
            for order in orders:
                commercial = order.partner_id.commercial_partner_id.with_company(company)
                active = bool(commercial) and commercial.clc_credit_limit_active
                limit = commercial.clc_credit_limit if active else 0.0
                balance = balances.get(commercial._origin.id, 0.0)
                amount = order.amount_total
                if order.currency_id and order.currency_id != company_currency:
                    amount = order.currency_id._convert(
                        amount,
                        company_currency,
                        company,
                        fields.Date.to_date(order.date_order) or today,
                    )
                available = limit - balance
                # A confirmed order is already part of the balance (invoiced or,
                # if enabled, uninvoiced): do not subtract it a second time.
                is_quotation = order.state in ('draft', 'sent')
                available_after = available - amount if is_quotation else available
                exceeded = (
                    active
                    and is_quotation
                    and company_currency.compare_amounts(available_after, 0.0) < 0
                )
                order.clc_credit_limit_active = active
                order.clc_credit_limit = limit
                order.clc_open_balance = balance
                order.clc_available_credit = available
                order.clc_order_amount = amount
                order.clc_available_after_order = available_after
                order.clc_excess_amount = -available_after if exceeded else 0.0
                order.clc_limit_exceeded = exceeded

    def _clc_format_amount(self, amount):
        self.ensure_one()
        return format_amount(self.env, amount, self.clc_company_currency_id)

    def _clc_get_exceeded_message(self):
        """Return the error message raised when confirming an order over the limit."""
        self.ensure_one()
        return self.env._(
            "Credit limit exceeded for customer %(partner)s.\n"
            "Limit: %(limit)s — Open balance: %(open)s — This order: %(amount)s — Over by: %(excess)s.\n"
            "Ask a Credit Limit Manager to confirm or to update the limit.",
            partner=self.partner_id.commercial_partner_id.display_name,
            limit=self._clc_format_amount(self.clc_credit_limit),
            open=self._clc_format_amount(self.clc_open_balance),
            amount=self._clc_format_amount(self.clc_order_amount),
            excess=self._clc_format_amount(self.clc_excess_amount),
        )

    def _clc_get_override_note(self):
        """Return the chatter note posted when a manager overrides the limit."""
        self.ensure_one()
        return self.env._(
            "Confirmed above credit limit by %(user)s (limit %(limit)s, open balance %(open)s, order %(amount)s).",
            user=self.env.user.name,
            limit=self._clc_format_amount(self.clc_credit_limit),
            open=self._clc_format_amount(self.clc_open_balance),
            amount=self._clc_format_amount(self.clc_order_amount),
        )

    def action_confirm(self):
        """Block the confirmation of quotations exceeding the customer credit limit.

        Credit Limit Managers may confirm them anyway; a note is then posted in
        the chatter of each order confirmed above the limit.
        """
        self.invalidate_recordset(CLC_COMPUTED_FIELDS)
        over_limit = self.filtered('clc_limit_exceeded')
        override_notes = {}
        if over_limit:
            if not self.env.user.has_group(CLC_MANAGER_GROUP):
                raise UserError(over_limit[0]._clc_get_exceeded_message())
            override_notes = {order: order._clc_get_override_note() for order in over_limit}
        res = super().action_confirm()
        for order, note in override_notes.items():
            order.message_post(body=note, subtype_xmlid='mail.mt_note')
        return res
