from odoo import api, fields, models
from odoo.fields import Domain


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    avoir_move_ids = fields.One2many(
        comodel_name='account.move',
        inverse_name='avoir_sale_order_id',
        string='Avoirs Financières',
    )

    @api.depends('order_line.invoice_lines', 'avoir_move_ids')
    def _get_invoiced(self):
        super()._get_invoiced()
        for order in self:
            extra = order.avoir_move_ids.filtered(
                lambda move: move.move_type in ('out_invoice', 'out_refund')
            )
            if extra:
                order.invoice_ids |= extra
                order.invoice_count = len(order.invoice_ids)

    def _search_invoice_ids(self, operator, value):
        domain = super()._search_invoice_ids(operator, value)
        if domain is NotImplemented or operator not in ('=', 'in') or not value:
            return domain
        move_ids = value if isinstance(value, (list, tuple, set)) else [value]
        move_ids = [move_id for move_id in move_ids if isinstance(move_id, int)]
        orders = self.env['account.move'].browse(move_ids).avoir_sale_order_id
        if not orders:
            return domain
        return Domain.OR([domain, [('id', 'in', orders.ids)]])
