{
    'name': 'Sales: Customer Payments (read-only)',
    'version': '19.0.1.0.0',
    'summary': 'Lets salespeople see the payments of their own customers without accounting access',
    'category': 'Sales',
    'depends': ['sale', 'account'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/account_payment_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}