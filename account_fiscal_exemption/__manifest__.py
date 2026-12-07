{
    'name': "Attestation d'exonération fiscale",
    'version': '19.0.1.0.0',
    'category': 'Accounting/Accounting',
    'summary': "Attestation d'exonération sur le contact, contrôlée à la validation des factures clients",
    'description': """
Centralise l'attestation d'exonération (numéro, date de validité, fichier) sur le contact,
l'affiche sur la facture client (lecture seule) et bloque la validation si elle est
absente ou expirée. La position fiscale n'est jamais modifiée automatiquement.
    """,
    'author': 'Namci Maher',
    'depends': ['account'],
    'data': [
        'views/res_partner_views.xml',
        'views/account_fiscal_position_views.xml',
        'views/account_move_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}
