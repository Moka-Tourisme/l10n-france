# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = "product.category"

    vat_on_margin = fields.Boolean(
        string="VAT on Margin",
        help="The products of this category are sold under the margin scheme.",
    )
