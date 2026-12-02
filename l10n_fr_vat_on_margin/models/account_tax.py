# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AccountTax(models.Model):
    _inherit = "account.tax"

    vat_on_margin = fields.Boolean(
        string="VAT on Margin",
        help="The lines carrying this tax belong to the margin scheme of travel "
        "agencies: the VAT is declared on the margin, not on the invoice.",
    )
