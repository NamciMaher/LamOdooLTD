{
    'name': 'Customer Credit Limit',
    'version': '19.0.1.0.0',
    'category': 'Sales',
    'summary': 'Per-customer credit limit with blocking of sales order confirmation',
    'description': """
Customer Credit Limit
=====================

* Set a credit limit per customer (commercial partner, company dependent).
* Compute the open (unpaid) customer invoice balance and the remaining credit.
* Display limit, used amount and available amount live on quotations.
* Block the confirmation of quotations that would exceed the limit;
  members of the "Credit Limit Manager" group can override the block
  (a note is posted in the chatter).
* Optionally include confirmed but not yet invoiced sales orders in the
  balance (Sales settings).

This module uses its own fields and does not rely on the native
"Sales Credit Limit" feature of Invoicing. Disable the native setting
(Invoicing > Settings > Customer Payments > Sales Credit Limit) to avoid
displaying two credit banners on quotations.
""",
    'author': 'Maher namci',
    'license': 'LGPL-3',
    'depends': ['base', 'sale', 'account'],
    'data': [
        'security/customer_limit_credit_security.xml',
        'views/res_partner_views.xml',
        'views/sale_order_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
}
