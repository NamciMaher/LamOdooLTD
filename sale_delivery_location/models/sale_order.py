import logging

from odoo import api, fields, models
from odoo.tools import SQL

_logger = logging.getLogger(__name__)

LOGGED_ORDERS_LIMIT = 500


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Snapshot of the delivery address location: computed from partner_shipping_id only,
    # so that later edits on the partner record do not alter existing orders.
    delivery_city_id = fields.Many2one(
        comodel_name='res.city',
        string="Delivery City",
        compute='_compute_delivery_location',
        store=True, readonly=False, precompute=True,
        index=True,
    )
    delivery_state_id = fields.Many2one(
        comodel_name='res.country.state',
        string="Delivery State",
        compute='_compute_delivery_location',
        store=True, readonly=False, precompute=True,
        index=True,
    )
    delivery_country_id = fields.Many2one(
        comodel_name='res.country',
        string="Delivery Country",
        compute='_compute_delivery_location',
        store=True, readonly=False, precompute=True,
        index=True,
    )

    @api.depends('partner_shipping_id')
    def _compute_delivery_location(self):
        for order in self:
            partner = order.partner_shipping_id
            order.delivery_city_id = partner.city_id
            order.delivery_state_id = partner.state_id
            order.delivery_country_id = partner.country_id

    @api.onchange('delivery_city_id')
    def _onchange_delivery_city_id(self):
        city = self.delivery_city_id
        if city:
            if city.state_id:
                self.delivery_state_id = city.state_id
            self.delivery_country_id = city.country_id

    @api.onchange('delivery_state_id')
    def _onchange_delivery_state_id(self):
        if self.delivery_state_id.country_id:
            self.delivery_country_id = self.delivery_state_id.country_id

    # ------------------------------------------------------------
    # Backfill
    # ------------------------------------------------------------

    @api.model
    def _backfill_delivery_location(self, order_ids=None, only_missing=False):
        """Populate the delivery location of existing orders from their current delivery address.

        :param order_ids: restrict to these sale order ids (all orders when None)
        :param only_missing: only fill empty values, keep the existing snapshot values
        :return: dict with the number of processed orders and orders left without a city
        """
        self.env['res.partner'].flush_model(['city_id', 'state_id', 'country_id'])
        self.flush_model(['partner_shipping_id', *self._delivery_location_fields()])

        if only_missing:
            assignments = SQL("""
                delivery_city_id = COALESCE(so.delivery_city_id, partner.city_id),
                delivery_state_id = COALESCE(so.delivery_state_id, partner.state_id),
                delivery_country_id = COALESCE(so.delivery_country_id, partner.country_id)
            """)
            filters = [SQL("so.delivery_city_id IS NULL")]
        else:
            assignments = SQL("""
                delivery_city_id = partner.city_id,
                delivery_state_id = partner.state_id,
                delivery_country_id = partner.country_id
            """)
            filters = []
        if order_ids is not None:
            filters.append(SQL("so.id IN %s", tuple(order_ids) or (0,)))
        where = SQL(" AND ").join([SQL("partner.id = so.partner_shipping_id"), *filters])

        self.env.cr.execute(SQL("""
            UPDATE sale_order so
               SET %s
              FROM res_partner partner
             WHERE %s
        """, assignments, where))
        processed = self.env.cr.rowcount
        self.invalidate_model(self._delivery_location_fields())

        scope = SQL("so.id IN %s", tuple(order_ids) or (0,)) if order_ids is not None else SQL("TRUE")
        self.env.cr.execute(SQL("""
            SELECT so.name
              FROM sale_order so
             WHERE so.delivery_city_id IS NULL AND %s
          ORDER BY so.id
        """, scope))
        names = [name for (name,) in self.env.cr.fetchall()]
        result = {
            'processed': processed,
            'without_city': len(names),
            'orders_without_city': names,
        }
        self._log_backfill_report(result)
        return result

    @api.model
    def _delivery_location_fields(self):
        return ['delivery_city_id', 'delivery_state_id', 'delivery_country_id']

    @api.model
    def _log_backfill_report(self, result):
        _logger.info(
            "Delivery location backfill: %(processed)s orders processed, "
            "%(without_city)s without delivery city.",
            result,
        )
        names = result['orders_without_city']
        if names:
            _logger.warning(
                "Delivery location backfill: orders without delivery city%s: %s",
                f" (first {LOGGED_ORDERS_LIMIT})" if len(names) > LOGGED_ORDERS_LIMIT else "",
                ", ".join(names[:LOGGED_ORDERS_LIMIT]),
            )

    def action_fill_missing_delivery_location(self):
        result = self._backfill_delivery_location(order_ids=self.ids, only_missing=True)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._("Delivery location"),
                'message': self.env._(
                    "%(processed)s orders updated. %(without_city)s orders still without delivery city.",
                    processed=result['processed'],
                    without_city=result['without_city'],
                ),
                'type': 'warning' if result['without_city'] else 'success',
                'sticky': bool(result['without_city']),
            },
        }
