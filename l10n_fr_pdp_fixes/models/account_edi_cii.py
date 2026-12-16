# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# UNTDID 2475 code of BT-8 for the CII syntax: VAT due when the payment is received.
DUE_DATE_PAYMENT = 72


class AccountEdiCii(models.AbstractModel):
    _inherit = "account.edi.cii"

    def _cii_get_applicable_trade_tax_node(self, vals, trade_tax_values):
        """Say when the VAT of services is due (Odoo always writes the invoice date)."""
        node = super()._cii_get_applicable_trade_tax_node(vals, trade_tax_values)
        invoice = vals["invoice"]
        taxes = invoice._l10n_fr_pdp_fixes_get_vat_taxes().filtered(
            lambda tax: tax.amount == trade_tax_values["rate_applicable_percent"]
        )
        if (
            invoice.company_id.account_fiscal_country_id.code == "FR"
            and node.get("ram:DueDateTypeCode")
            and taxes
            and all(
                tax.tax_scope == "service" and tax.tax_exigibility == "on_payment"
                for tax in taxes
            )
        ):
            node["ram:DueDateTypeCode"] = {"_text": DUE_DATE_PAYMENT}
        return node
