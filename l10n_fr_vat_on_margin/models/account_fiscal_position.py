# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AccountFiscalPosition(models.Model):
    _inherit = "account.fiscal.position"

    vat_on_margin = fields.Boolean(
        string="VAT on Margin",
        help="Check this box if the fiscal position applies the margin scheme "
        "of travel agencies.",
    )
