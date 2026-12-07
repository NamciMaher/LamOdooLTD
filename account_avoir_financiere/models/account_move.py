from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

from .account_journal import AVF_JOURNAL_CODE


class AccountMove(models.Model):
    _inherit = 'account.move'

    is_avoir_financiere = fields.Boolean(
        string='Avoir Financière',
        compute='_compute_is_avoir_financiere',
    )
    avoir_sale_order_id = fields.Many2one(
        comodel_name='sale.order',
        string='Sale Order',
        copy=False,
        index=True,
        check_company=True,
        help="Sale order this financial credit belongs to. Product quantities on the order are left unchanged.",
    )

    @api.depends('journal_id.code')
    def _compute_is_avoir_financiere(self):
        for move in self:
            move.is_avoir_financiere = move.journal_id.code == AVF_JOURNAL_CODE

    @api.model
    def _get_avoir_financiere_action(self):
        """Open the avoir financière list with this company's AVF journal."""
        journal = self.env['account.journal'].search([
            ('code', '=', AVF_JOURNAL_CODE),
            ('type', '=', 'sale'),
            ('company_id', '=', self.env.company.id),
        ], limit=1)
        action = self.env['ir.actions.act_window']._for_xml_id(
            'account_avoir_financiere.action_move_out_refund_avf'
        )
        raw_context = action.get('context') or {}
        if isinstance(raw_context, str):
            raw_context = safe_eval(raw_context)
        context = dict(raw_context)
        context.update({
            'default_move_type': 'out_refund',
            'default_journal_code': AVF_JOURNAL_CODE,
            'display_account_trust': True,
        })
        if journal:
            context['default_journal_id'] = journal.id
        action['context'] = context
        return action

    def _search_default_journal(self):
        self.ensure_one()
        if (
            self.env.context.get('default_journal_code') == AVF_JOURNAL_CODE
            and self.is_sale_document(include_receipts=True)
        ):
            company = self.company_id or self.env.company
            journal = self.env['account.journal'].search([
                *self.env['account.journal']._check_company_domain(company),
                ('type', '=', 'sale'),
                ('code', '=', AVF_JOURNAL_CODE),
            ], limit=1)
            if journal:
                return journal
        return super()._search_default_journal()

    @api.depends('move_type', 'origin_payment_id', 'statement_line_id')
    def _compute_journal_id(self):
        super()._compute_journal_id()
        if self.env.context.get('default_journal_code') != AVF_JOURNAL_CODE:
            return
        for move in self:
            if move._origin.journal_id:
                continue
            company = move.company_id or self.env.company
            journal = move.journal_id
            if journal.code == AVF_JOURNAL_CODE and journal.company_id == company:
                continue
            avf_journal = move._search_default_journal()
            if avf_journal:
                move.journal_id = avf_journal

    @api.model
    def _cleanup_legacy_avoir_report(self):
        """Drop the old extension of the standard invoice report.

        That extension added a second title next to the new one, which
        printed "Avoir Financier Avoir Financière".
        """
        View = self.env['ir.ui.view'].sudo()
        data = self.env['ir.model.data'].sudo().search([
            ('module', '=', 'account_avoir_financiere'),
            ('name', '=', 'report_invoice_document_avoir_financiere'),
            ('model', '=', 'ir.ui.view'),
        ])
        parent = self.env.ref('account.report_invoice_document', raise_if_not_found=False)
        legacy = View.browse(data.mapped('res_id')).exists()
        if parent:
            legacy |= View.search([
                ('inherit_id', '=', parent.id),
                ('mode', '=', 'extension'),
                ('key', '=like', 'account_avoir_financiere.%'),
            ])
        if legacy:
            legacy.unlink()
        data.exists().unlink()

    def _get_avoir_financier_report(self):
        return self.env.ref(
            'account_avoir_financiere.action_report_avoir_financier',
            raise_if_not_found=False,
        )

    def action_print_pdf(self):
        """AVF documents print the dedicated report, not the credit note PDF."""
        self.ensure_one()
        if self.journal_id.code == AVF_JOURNAL_CODE:
            report = self._get_avoir_financier_report()
            if report:
                return self._get_action_with_base_document_layout_configurator(
                    report.report_action(self.id, config=False)
                )
        return super().action_print_pdf()

    def action_print_avoir_financier(self):
        self.ensure_one()
        report = self._get_avoir_financier_report()
        if not report:
            raise UserError(_("The Avoir Financier report is not available. Upgrade the module."))
        return report.report_action(self)

    def action_avoir_financiere(self):
        """Open the wizard that credits a chosen amount without reversing invoice lines."""
        self.ensure_one()
        if self.move_type != 'out_invoice' or self.state != 'posted':
            raise UserError(_("An avoir financière can only be created from a posted customer invoice."))
        return {
            'name': _('Avoir Financière'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.avoir.financiere',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_move_id': self.id},
        }

    def write(self, vals):
        if 'journal_id' in vals:
            new_journal_id = vals['journal_id']
            if isinstance(new_journal_id, models.BaseModel):
                new_journal_id = new_journal_id.id
            locked = self.filtered(
                lambda move: move.journal_id.code == AVF_JOURNAL_CODE
                and move.journal_id.id != new_journal_id
            )
            if locked:
                raise UserError(_("The journal of an Avoir Financière cannot be changed."))
        return super().write(vals)
