{
    'name': 'Bank Bill Discounting',
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': "Remise d'effets à l'escompte",
    'description': """
Submit customer bills of exchange to a bank for discounting,
track each bill independently, and print the Remise Effets slip.
    """,
    'author': 'Maher Namci',
    'depends': ['account', 'mail'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/sequence.xml',
        'data/ir_cron.xml',
        'views/res_partner_bank_views.xml',
        'views/account_payment_views.xml',
        'views/bank_bill_discount_request_views.xml',
        'views/bank_bill_discount_config_views.xml',
        'wizard/create_discount_request_views.xml',
        'report/bank_bill_discount_report.xml',
        'report/bank_bill_discount_templates.xml',
        'views/bank_bill_discount_menus.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
