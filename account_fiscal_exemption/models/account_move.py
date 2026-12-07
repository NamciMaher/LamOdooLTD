from odoo import _, fields, models
from odoo.exceptions import ValidationError


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Champs informatifs : related en lecture seule vers le contact.
    attestation_number = fields.Char(
        related='partner_id.attestation_number', readonly=True)
    attestation_validity_date = fields.Date(
        related='partner_id.attestation_validity_date', readonly=True)
    attestation_file = fields.Binary(
        related='partner_id.attestation_file', readonly=True)
    attestation_filename = fields.Char(
        related='partner_id.attestation_filename', readonly=True)
    # Sert uniquement à conditionner l'affichage de la section dans la vue.
    fiscal_position_is_exoneration = fields.Boolean(
        related='fiscal_position_id.is_exoneration', readonly=True)

    def _check_fiscal_exemption(self):
        """Contrôle l'attestation d'exonération des factures clients concernées.

        Ne modifie jamais la position fiscale.
        """
        for move in self:
            if move.move_type != 'out_invoice' or not move.fiscal_position_id.is_exoneration:
                continue

            partner = move.partner_id
            missing = []
            if not partner.attestation_number:
                missing.append(_("le numéro d'attestation"))
            if not partner.attestation_validity_date:
                missing.append(_("la date de validité de l'attestation"))
            if not partner.attestation_file:
                missing.append(_("le fichier de l'attestation"))
            if missing:
                raise ValidationError(_(
                    "Attestation d'exonération incomplète pour la facture %(move)s.\n\n"
                    "La position fiscale « %(fpos)s » est une exonération, mais le contact "
                    "« %(partner)s » n'a pas renseigné : %(missing)s.\n"
                    "Complétez la fiche du contact ou modifiez la position fiscale de la facture.",
                    move=move.name or move.display_name,
                    fpos=move.fiscal_position_id.display_name,
                    partner=partner.display_name or _("(aucun)"),
                    missing=", ".join(missing),
                ))

            # Sans date de facture, Odoo utilisera la date du jour à la validation.
            invoice_date = move.invoice_date or fields.Date.context_today(move)
            if partner.attestation_validity_date < invoice_date:
                raise ValidationError(_(
                    "Attestation d'exonération non valide\n\n"
                    "La date de validité de l'attestation est antérieure à la date de "
                    "facturation. Veuillez vérifier l'attestation ou modifier la position "
                    "fiscale avant de valider la facture."
                ))

    def action_post(self):
        self._check_fiscal_exemption()
        return super().action_post()
