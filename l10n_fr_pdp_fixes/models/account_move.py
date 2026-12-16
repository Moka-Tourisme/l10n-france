# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class AccountMove(models.Model):
    _inherit = "account.move"

    def _l10n_fr_pdp_fixes_get_vat_taxes(self):
        """The VAT taxes (not the fixed charges) applied on the product lines."""
        self.ensure_one()
        return (
            self.invoice_line_ids.filtered(lambda line: line.display_type == "product")
            .tax_ids.flatten_taxes_hierarchy()
            .filtered(lambda tax: tax.amount_type != "fixed")
        )
