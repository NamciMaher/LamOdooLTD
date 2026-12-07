from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Technique : vrai si la position fiscale du contact est une exonération.
    # Sert à afficher / rendre obligatoires les champs d'attestation dans la vue.
    is_exoneration_position = fields.Boolean(
        related='property_account_position_id.is_exoneration', readonly=True)

    attestation_number = fields.Char(string="Numéro Attestation", copy=False)
    attestation_validity_date = fields.Date(string="Date de validité", copy=False)
    attestation_file = fields.Binary(string="Fichier de l'attestation", attachment=True, copy=False)
    attestation_filename = fields.Char(string="Nom du fichier de l'attestation", copy=False)
