{
    'name': "Sale Delivery Location",
    'version': '19.0.1.0.0',
    'category': 'Sales/Sales',
    'summary': "Delivery city, state and country on sale orders, available in sales analysis",
    'description': """
Snapshot of the delivery address location (city, state, country) on each sale order,
taken from the delivery address (partner_shipping_id), and exposed in Sales > Reporting.
    """,
    'author': "Concorde Industrie Tunisie",
    'license': 'LGPL-3',
    'depends': [
        'sale',
        'base_address_extended',
    ],
    'data': [
        'data/ir_actions_server.xml',
        'views/sale_order_views.xml',
        'report/sale_report_views.xml',
    ],
    'installable': True,
    'application': False,
}
