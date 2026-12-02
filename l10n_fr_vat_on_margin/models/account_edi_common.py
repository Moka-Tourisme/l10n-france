# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.tools import html2plaintext


class AccountEdiCommon(models.AbstractModel):
    _inherit = "account.edi.common"

    def _get_tax_unece_codes(self, customer, supplier, tax):
        """Margin scheme: the exemption reason text is the legal mention of the
        tax, not the generic label of the VATEX code (which says "second hand
        means of transport" for VATEX-EU-D)."""
        res = super()._get_tax_unece_codes(customer, supplier, tax)
        if (
            tax
            and tax.vat_on_margin
            and res.get("tax_category_code") == "E"
            and tax.invoice_legal_notes
        ):
            note = html2plaintext(tax.invoice_legal_notes).strip()
            if note:
                res["tax_exemption_reason"] = note
        return res
