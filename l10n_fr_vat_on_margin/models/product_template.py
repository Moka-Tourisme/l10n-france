# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    vat_on_margin = fields.Boolean(
        string="VAT on Margin",
        help="The product is a travel service sold under the margin scheme. "
        "On a document with a margin scheme fiscal position, it is booked on "
        "the margin accounts whatever its own accounts are. The product "
        "category can carry the same setting.",
    )

    def _is_vat_on_margin(self):
        """The product, or else the closest category that says so."""
        self.ensure_one()
        if self.vat_on_margin:
            return True
        categ = self.categ_id
        while categ:
            if categ.vat_on_margin:
                return True
            categ = categ.parent_id
        return False

    def get_product_accounts(self, fiscal_pos=None):
        accounts = super().get_product_accounts(fiscal_pos=fiscal_pos)
        if fiscal_pos and fiscal_pos.vat_on_margin and self._is_vat_on_margin():
            template = self.env["account.chart.template"].with_company(
                fiscal_pos.company_id or self.env.company
            )
            accounts["income"] = (
                template.env.company.vat_margin_ttc_account_id or accounts["income"]
            )
            accounts["expense"] = (
                template.ref("vat_margin_604500", raise_if_not_found=False)
                or accounts["expense"]
            )
        return accounts
