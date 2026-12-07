{
    'name': 'Avoir Financière',
    'version': '19.0.1.4.0',
    'category': 'Accounting/Accounting',
    'summary': 'Financial customer credit for a chosen amount, linked to the sale order',
    'description': """
Avoir Financière
================

Add an Accounting > Customers menu and an invoice button for a financial
credit note on the AVF journal. The document does not reverse the invoice
lines: you enter the amount to credit, and it stays linked to the same
sale order. Posted documents are numbered AVF/YYYY/00001.
""",
    "author": "OBG",
    'license': 'LGPL-3',
    'depends': ['account', 'sale'],
    'data': [
        'security/ir.model.access.csv',
        'data/account_journal_data.xml',
        'wizard/account_avoir_financiere_views.xml',
        'views/account_move_views.xml',
        'report/report_invoice.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
}
