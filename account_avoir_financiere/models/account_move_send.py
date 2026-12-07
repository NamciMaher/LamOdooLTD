from odoo import models

from .account_journal import AVF_JOURNAL_CODE


class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    def _get_default_pdf_report_id(self, move):
        if move.journal_id.code == AVF_JOURNAL_CODE:
            report = move._get_avoir_financier_report()
            if report:
                return report
        return super()._get_default_pdf_report_id(move)
