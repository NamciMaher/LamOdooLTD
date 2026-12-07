# account_fiscal_exemption (Odoo 19 Enterprise)

Gestion de l'attestation d'exonération fiscale des clients.

## Fonctionnement

- **Contact (`res.partner`)** : Numéro Attestation, Date de validité, Fichier, saisis dans
  l'onglet Facturation, zone *Information fiscale*, sous la Position fiscale. Ces champs ne sont
  visibles, et obligatoires dans le formulaire, que si la position fiscale du contact a
  `is_exoneration` cochée. Le contrôle à la validation de la facture reste actif (filet de sécurité
  pour les imports, l'API ou les contacts existants).
- **Position fiscale (`account.fiscal.position`)** : case *Exonération fiscale*
  (`is_exoneration`). L'identification ne dépend jamais du nom de la position.
- **Facture client (`account.move`)** : section « Attestation d'exonération » en lecture seule
  (champs `related` vers `partner_id`), affichée si `fiscal_position_id.is_exoneration`.
- **Validation (`action_post`)** : pour les `out_invoice` avec une position d'exonération :
  1. numéro, date et fichier sont obligatoires sur le contact (`ValidationError` précisant
     l'élément manquant) ;
  2. `attestation_validity_date >= invoice_date`, sinon blocage avec le message
     « Attestation d'exonération non valide ».

## Règles

- La position fiscale n'est **jamais** modifiée automatiquement. En cas d'attestation
  expirée : mettre à jour le contact, ou changer la position fiscale, puis valider.
- Factures clients uniquement (`out_invoice`) ; avoirs et factures fournisseurs non concernés.
- **Facture sans `invoice_date`** : la date du jour est utilisée pour le contrôle, comme le
  fait Odoo lui-même à la validation.
- Le contrôle porte sur `partner_id` de la facture (et non sur le partenaire commercial parent).

## Technique

- Aucun modèle créé : pas de `ir.model.access.csv` nécessaire. Les droits existants de
  `res.partner`, `account.fiscal.position` et `account.move` s'appliquent.
- Champ technique `attestation_filename` ajouté pour conserver le nom du fichier au téléchargement.
- Aucune modification du core. Tests : `odoo -i account_fiscal_exemption --test-tags /account_fiscal_exemption`.
