from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class AccountAvoirFinanciere(models.TransientModel):
    _name = 'account.avoir.financiere'
    _description = 'Avoir Financière'

    move_id = fields.Many2one(
        comodel_name='account.move',
        string='Invoice',
        required=True,
        readonly=True,
        domain=[('move_type', '=', 'out_invoice'), ('state', '=', 'posted')],
    )
    company_id = fields.Many2one(related='move_id.company_id')
    currency_id = fields.Many2one(related='move_id.currency_id')
    available_sale_order_ids = fields.Many2many(
        comodel_name='sale.order',
        compute='_compute_sale_order_id',
    )
    sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Sale Order',
        compute='_compute_sale_order_id',
        store=True,
        readonly=False,
        domain="[('id', 'in', available_sale_order_ids)]",
    )
    amount = fields.Monetary(string='Amount', required=True)
    tax_ids = fields.Many2many(
        comodel_name='account.tax',
        string='Taxes',
        domain="[('type_tax_use', '=', 'sale'), ('company_id', '=', company_id)]",
        help="Leave empty to credit exactly the amount entered.",
    )
    label = fields.Char(string='Label', default=lambda self: _('Avoir Financier'))
    date = fields.Date(string='Date', required=True, default=fields.Date.context_today)

    @api.depends('move_id')
    def _compute_sale_order_id(self):
        for wizard in self:
            orders = wizard.move_id.invoice_line_ids.sale_line_ids.order_id
            wizard.available_sale_order_ids = orders
            if wizard.sale_order_id and wizard.sale_order_id in orders:
                continue
            wizard.sale_order_id = orders[:1]

    @api.constrains('amount')
    def _check_amount(self):
        for wizard in self:
            if wizard.currency_id.compare_amounts(wizard.amount, 0.0) <= 0:
                raise UserError(_("The amount must be greater than zero."))

    def action_create(self):
        """Create a draft AVF credit for the entered amount, linked to the sale order."""
        self.ensure_one()
        invoice = self.move_id
        if invoice.move_type != 'out_invoice' or invoice.state != 'posted':
            raise UserError(_("An avoir financière can only be created from a posted customer invoice."))
        if self.available_sale_order_ids and not self.sale_order_id:
            raise UserError(_("Select the sale order this avoir financière belongs to."))

        journal = self.env['account.journal']._ensure_avoir_financiere_journal(invoice.company_id)
        product_lines = invoice.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
        account = product_lines[:1].account_id or journal.default_account_id
        if not account:
            raise UserError(_("Set an income account on the invoice or on the AVF journal before creating the avoir financière."))

        sale_order = self.sale_order_id
        avoir = self.env['account.move'].create({
            'move_type': 'out_refund',
            'journal_id': journal.id,
            'partner_id': invoice.partner_id.id,
            'currency_id': invoice.currency_id.id,
            'invoice_date': self.date,
            'date': self.date,
            'ref': invoice.name,
            'invoice_origin': sale_order.name or invoice.invoice_origin,
            'reversed_entry_id': invoice.id,
            'avoir_sale_order_id': sale_order.id,
            'fiscal_position_id': invoice.fiscal_position_id.id,
            'invoice_user_id': invoice.invoice_user_id.id,
            'invoice_line_ids': [Command.create({
                'name': self.label or _('Avoir Financier'),
                'quantity': 1.0,
                'price_unit': self.amount,
                'account_id': account.id,
                'tax_ids': [Command.set(self.tax_ids.ids)],
            })],
        })
        return {
            'name': _('Avoir Financière'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': avoir.id,
            'context': {
                'default_move_type': 'out_refund',
                'default_journal_code': 'AVF',
            },
        }
