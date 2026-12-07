from odoo import fields, models


class SaleReport(models.Model):
    _inherit = 'sale.report'

    delivery_city_id = fields.Many2one(comodel_name='res.city', string="Delivery City", readonly=True)
    delivery_state_id = fields.Many2one(
        comodel_name='res.country.state', string="Delivery State", readonly=True)
    delivery_country_id = fields.Many2one(
        comodel_name='res.country', string="Delivery Country", readonly=True)

    def _select_additional_fields(self):
        res = super()._select_additional_fields()
        res.update({
            'delivery_city_id': 's.delivery_city_id',
            'delivery_state_id': 's.delivery_state_id',
            'delivery_country_id': 's.delivery_country_id',
        })
        return res

    def _group_by_sale(self):
        res = super()._group_by_sale()
        res += """,
            s.delivery_city_id,
            s.delivery_state_id,
            s.delivery_country_id"""
        return res
