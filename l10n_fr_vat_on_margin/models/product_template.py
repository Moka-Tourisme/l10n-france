# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    vat_on_margin = fields.Boolean(
        string="VAT on Margin",
        help="The product is sold under the margin scheme.",
    )
