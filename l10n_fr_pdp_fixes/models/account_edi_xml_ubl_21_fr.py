# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# UNTDID 2005 codes of BT-8 for the UBL syntax.
DUE_DATE_INVOICE = 3
DUE_DATE_PAYMENT = 432


class AccountEdiXmlUBL21FR(models.AbstractModel):
    _inherit = "account.edi.xml.ubl_21_fr"

    def _add_invoice_header_nodes(self, document_node, vals):
        """Say when the VAT of services is due (BT-8).

        Without it, a French reader takes the VAT of a service as due when the
        payment is received, even for a company that opted for the invoice date.
        """
        super()._add_invoice_header_nodes(document_node, vals)
        invoice = vals["invoice"]
        services = invoice._l10n_fr_pdp_fixes_get_vat_taxes().filtered(
            lambda tax: tax.tax_scope == "service"
        )
        if not services or invoice.company_id.account_fiscal_country_id.code != "FR":
            return
        on_invoice = any(tax.tax_exigibility == "on_invoice" for tax in services)
        code = {"_text": DUE_DATE_INVOICE if on_invoice else DUE_DATE_PAYMENT}
        period = document_node.get("cac:InvoicePeriod")
        if period is None:
            document_node["cac:InvoicePeriod"] = {"cbc:DescriptionCode": code}
        elif isinstance(period, dict):
            period.setdefault("cbc:DescriptionCode", code)
