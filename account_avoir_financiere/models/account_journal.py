from odoo import _, api, models
from odoo.exceptions import UserError

AVF_JOURNAL_CODE = 'AVF'


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    @api.depends('type', 'code')
    def _compute_refund_sequence(self):
        """Keep AVF numbers as AVF/YYYY/00001.

        A sales journal enables "Dedicated Credit Note Sequence" by default,
        which prefixes credit notes with R (RAVF/YYYY/00001). This journal is
        already dedicated to avoirs financières, so that prefix must stay off.
        """
        super()._compute_refund_sequence()
        for journal in self.filtered(lambda journal: journal.code == AVF_JOURNAL_CODE):
            journal.refund_sequence = False

    @api.model
    def _ensure_avoir_financiere_journals(self):
        for company in self.env['res.company'].sudo().search([]):
            self._ensure_avoir_financiere_journal(company)

    @api.model
    def _ensure_avoir_financiere_journal(self, company):
        """Create the AVF sales journal for ``company`` when it is missing.

        The journal is not given an XML id on purpose: uninstalling the module
        must not delete a journal that already holds posted entries.
        """
        company.ensure_one()
        Journal = self.sudo().with_company(company)
        journal = Journal.search([
            ('code', '=', AVF_JOURNAL_CODE),
            ('company_id', '=', company.id),
        ], limit=1)
        if journal and journal.type != 'sale':
            raise UserError(_(
                "Company %(company)s already has a journal with code AVF (%(journal)s) "
                "whose type is not Sales. Rename that journal before using Avoir Financière.",
                company=company.display_name,
                journal=journal.display_name,
            ))

        main_sale = Journal.search([
            ('type', '=', 'sale'),
            ('company_id', '=', company.id),
            ('code', '!=', AVF_JOURNAL_CODE),
        ], order='sequence, id', limit=1)

        if journal:
            if not journal.default_account_id and main_sale.default_account_id:
                journal.default_account_id = main_sale.default_account_id
            return journal

        vals = {
            'name': 'Avoir Financière',
            'code': AVF_JOURNAL_CODE,
            'type': 'sale',
            'company_id': company.id,
            # Stay after the main sales journal so ordinary invoices keep it.
            'sequence': 100,
            'refund_sequence': False,
        }
        if main_sale.default_account_id:
            vals['default_account_id'] = main_sale.default_account_id.id
        journal = Journal.create(vals)
        if journal.refund_sequence:
            journal.refund_sequence = False
        return journal
