import base64
from datetime import date, datetime

from odoo.tools import date_utils

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

import logging
_logger = logging.getLogger(__name__)


class HrCnss(models.Model):
    _name = "hr.jc_cnss"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date desc"
    _description = (
        "The National Social Security Fund (CNSS) allows you to check "
        "the quarterly declaration of employees and wages"
    )

    name = fields.Char(
        string="Reference",
        default=lambda self: _("New"),
        copy=False,
        readonly=True,
        index=True,
    )
    quarter = fields.Selection(
        [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")],
        string="Quarter",
        help="Choose the quarter of the quarterly declaration of employees and wages",
    )
    year = fields.Selection(
        selection="year_selection",
        string="Year",
        default=datetime.now().strftime("%Y"),
        help="Choose the year of the quarterly declaration of employees and wages  ",
    )
    contract_type_id = fields.Many2one("hr.contract.type", "Contract Type")
    start_date = fields.Date(
        compute="_compute_quarter_year_date", string="start date", store=True
    )
    end_date = fields.Date(
        compute="_compute_quarter_year_date", string="end date", store=True
    )
    date = fields.Date(
        string="Date Of Declaration",
        help="Date Of Declaration",
        default=datetime.today(),
    )
    line_ids = fields.One2many("hr.jc_cnss.line", "cnss_id")
    company_id = fields.Many2one(
        "res.company", "Company", default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(
        "res.currency", "Currency", compute="_compute_currency_id", store=True
    )
    state = fields.Selection(
        [("draft", "Draft"), ("done", "Done")],
        string="Status",
        readonly=True,
        copy=False,
        default="draft",
        tracking=True,
        help="""* When the Cnss declaration is created the status is \'Draft\'.
                    \n* If the Cnss declaration is confirmed then status is set to \'Done\'.""",
    )
    total_sum = fields.Monetary(
        string="Total sum", compute="_compute_total_sum", store=True
    )
    date_document = fields.Date('Date du document', default=lambda *a: date.today())

    num_word = fields.Char(string=" Arrété à la somme de:", compute='_compute_amount_in_word')

    @api.depends('total_sum')
    def _compute_amount_in_word(self):
        self.ensure_one()	
        for r in self:
            r.num_word = str(r.currency_id.amount_to_text(r.total_sum)) 

    def _get_amount_in_word(self, amount):
        """Convertit un montant en texte en utilisant la devise du record."""
        self.ensure_one()
        if not self.currency_id:
            return ""
        return str(self.currency_id.amount_to_text(amount))

    def generate_info_file(self):
        employee_ids = []
        if not self.company_id.ssnid:
            raise UserError(_("SSN N° Company is empty"))
        num_employer = self.company_id.ssnid.zfill(10)
        if not self.contract_type_id.exploit_code:
            raise UserError(_("Exploit Code in the contract type is empty"))
        exploit_code = self.contract_type_id.exploit_code.zfill(4)
        quarter = dict(self._fields["quarter"].selection).get(self.quarter)
        year = self.year

        for line in self.line_ids:
            page = str(line.page).zfill(3)
            line_num = str(line.line).zfill(2)
            employee = f"{line.employee_id.name.upper():60}"
            ssnid = line.ssnid.replace('-', '').zfill(10) if line.ssnid else "".zfill(10)
            if not line.employee_id.cin:
                raise UserError(
                    _("Employee %s does not have a N° Carte d’identité!")
                    % line.employee_id.name
                )
            identification_id = line.employee_id.cin.zfill(8)
            salary = str(line.total).replace(".", "").zfill(10)
            blank_area = "".zfill(10)

            employee_ids.append(
                f"{num_employer}{exploit_code}{quarter}{year}{page}{line_num}"
                f"{ssnid}{employee}{identification_id}{salary}{blank_area}"
            )

        info_content = "\n".join(employee_ids)
        # ✅ Keep filename exactly as required (no extension)
        doc_name = f"DS{num_employer}{exploit_code}.{quarter}{year}"

        # Delete existing attachment with same name
        self.env["ir.attachment"].search([
            ("name", "=", doc_name),
            ("res_id", "=", self.id),
            ("res_model", "=", "hr.jc_cnss"),
        ]).unlink()

        attachment_values = {
            "name": doc_name,  # ✅ No extension
            "type": "binary",
            "datas": base64.b64encode(info_content.encode("utf-8")),
            "mimetype": "application/octet-stream",  # ✅ Prevent browsers from adding .txt
            "res_id": self.id,
            "res_model": "hr.jc_cnss",
        }
        self.env["ir.attachment"].create(attachment_values)

        self.write({"state": "done"})


    @api.ondelete(at_uninstall=False)
    def _unlink_cnss(self):
        for record in self:
            if record.state == "done":
                raise ValidationError(
                    "You can not delete a confirmed CNSS declaration."
                    " You must first cancel it."
                )

    @api.depends("line_ids.total")
    def _compute_total_sum(self):
        for record in self:
            record.total_sum = sum(line.total for line in record.line_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", _("New")) == _("New"):
                vals["name"] = self.env["ir.sequence"].next_by_code(
                    "hr.jc_cnss"
                ) or _("New")
        return super().create(vals_list)

    def action_print_declaration_cnss(self):
        return self.env.ref(
            "cnss_declaration.report_cnss_declaration_template"
        ).report_action(self)

    def print_report(self):
        return self.env.ref('cnss_declaration.action_report_cnas').report_action(self)
    
    def action_draft(self):
        if self.state == "done":
            # Delete attachments if they exist
            attachments = self.env["ir.attachment"].search(
                [("res_id", "=", self.id), ("res_model", "=", "hr.jc_cnss")]
            )
            attachments.unlink()
        self.write({"state": "draft"})

    @api.constrains("quarter", "year", "contract_type_id")
    def _check_cnss_declaration(self):
        for i in self:
            declarations = self.env["hr.jc_cnss"].search_count(
                [
                    ("quarter", "=", i.quarter),
                    ("year", "=", i.year),
                    ("contract_type_id", "=", i.contract_type_id.id),
                    ("company_id", "=", i.company_id.id),
                ]
            )
            if declarations > 1:
                raise ValidationError(
                    _(
                        "You already have a declaration on this date of the quarter with this year"
                    )
                )

    @api.depends("company_id")
    def _compute_currency_id(self):
        for order in self:
            order.currency_id = order.company_id.currency_id

    @api.depends("quarter", "year")
    def _compute_quarter_year_date(self):
        for record in self:
            if record.quarter and record.year:
                # Convertir le trimestre en mois de début
                if record.quarter == "1":
                    month = "01"  # Janvier
                elif record.quarter == "2":
                    month = "04"  # Avril
                elif record.quarter == "3":
                    month = "07"  # Juillet
                elif record.quarter == "4":
                    month = "10"  # Octobre
                else:
                    month = "01"  # Valeur par défaut au cas où

                # Construire une date de référence au 1er jour du trimestre
                dte = datetime.strptime(f"01/{month}/{record.year}", "%d/%m/%Y")

                # Obtenir les dates de début et de fin du trimestre via Odoo
                dte_start, dte_end = date_utils.get_quarter(dte)

                # Mettre à jour les champs calculés
                record.start_date = dte_start
                record.end_date = dte_end
            else:
                record.start_date = False
                record.end_date = False

    @api.model
    def year_selection(self):
        now = datetime.now()
        year = int(now.strftime("%Y")) - 10
        end_year = int(now.strftime("%Y"))

        year_list = []
        while year <= end_year:
            year_list.append((str(year), str(year)))
            year += 1
        return list(reversed(year_list))
        
    @api.onchange("quarter", "year", "contract_type_id")
    def _get_lines(self):
        if not (self.quarter and self.year and self.contract_type_id):
            return

        self.line_ids = [(5, 0, 0)]  # réinitialiser les lignes

        # Mois du trimestre
        quarter_months = {
            "1": [1, 2, 3],
            "2": [4, 5, 6],
            "3": [7, 8, 9],
            "4": [10, 11, 12],
        }[self.quarter]

        # Recherche de tous les bulletins du trimestre concerné
        payslips = self.env["hr.payslip"].search([
            ("date_from", ">=", self.start_date),
            ("date_to", "<=", self.end_date),
            ("state", "in", ["validated", "paid"]),
            ("version_id.contract_type_id", "=", self.contract_type_id.id),
        ])

        employee_data = {}

        for slip in payslips:
            employee_id = slip.employee_id.id
            month = slip.date_from.month
            brut = slip.brutnc_amount or 0.0

            if employee_id not in employee_data:
                employee_data[employee_id] = {"gross_1": 0, "gross_2": 0, "gross_3": 0}

            # Remplir la colonne correspondant au mois
            if month == quarter_months[0]:
                employee_data[employee_id]["gross_1"] += brut
            elif month == quarter_months[1]:
                employee_data[employee_id]["gross_2"] += brut
            elif month == quarter_months[2]:
                employee_data[employee_id]["gross_3"] += brut

        # Générer les lignes
        page = 1
        line_num = 1
        new_lines = []
        for employee_id, data in employee_data.items():
            total = data["gross_1"] + data["gross_2"] + data["gross_3"]
            employee = self.env["hr.employee"].browse(employee_id)

            new_lines.append((
                0, 0, {
                    "page": page,
                    "line": line_num,
                    "employee_id": employee_id,
                    "ssnid": employee.ssnid or "",
                    "gross_1": data["gross_1"],
                    "gross_2": data["gross_2"],
                    "gross_3": data["gross_3"],
                    "total": total,
                }
            ))

            if line_num == 12:
                line_num = 1
                page += 1
            else:
                line_num += 1

        self.line_ids = new_lines


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Currency",
        related="company_id.currency_id",
        store=True,
        readonly=True
    )

    brutnc_amount = fields.Monetary(
        string="Montant BRUTNC",
        compute="_compute_brutnc_amount",
        store=True,
        currency_field="currency_id"
    )

    @api.depends("line_ids.total", "line_ids.code")
    def _compute_brutnc_amount(self):
        for slip in self:
            brutnc_lines = slip.line_ids.filtered(lambda l: l.code == "BRUTNC")
            slip.brutnc_amount = sum(brutnc_lines.mapped("total"))                 
