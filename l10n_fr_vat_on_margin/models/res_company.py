# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    vat_margin_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Margin VAT Journal",
        domain="[('type', '=', 'general')]",
        check_company=True,
        help="Miscellaneous journal that receives the monthly margin VAT entry.",
    )
    vat_margin_ttc_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Margin Sales Account (VAT incl.)",
        check_company=True,
        help="Income account debited by the monthly entry: it holds the sales "
        "of the margin scheme at their VAT-included amount.",
    )
    vat_margin_ht_account_id = fields.Many2one(
        comodel_name="account.account",
        string="Margin Account (VAT excl.)",
        check_company=True,
        help="Income account credited by the monthly entry with the margin "
        "excluding VAT.",
    )
    vat_margin_tax_id = fields.Many2one(
        comodel_name="account.tax",
        string="Margin VAT Tax",
        domain="[('type_tax_use', '=', 'sale')]",
        check_company=True,
        help="Tax used by the monthly entry. It feeds the VAT return (box 08).",
    )
