# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo import models

NS = {
    "ram": "urn:un:unece:uncefact:data:standard:"
    "ReusableAggregateBusinessInformationEntity:100",
    "qdt": "urn:un:unece:uncefact:data:standard:QualifiedDataType:100",
}


class AccountEdiXmlCII(models.AbstractModel):
    _inherit = "account.edi.xml.cii"

    def _export_invoice(self, invoice, *args, **kwargs):
        """A credit note cites the invoice it corrects (BG-3, BR-FR-CO-05).

        The Factur-X template of Odoo has no place for it in every version, so
        the reference is added to the file once it is generated.
        """
        content, errors = super()._export_invoice(invoice, *args, **kwargs)
        origin = invoice.reversed_entry_id
        if (
            invoice.move_type in ("out_refund", "in_refund")
            and invoice.company_id.account_fiscal_country_id.code == "FR"
            and origin.name
            and origin.invoice_date
            and content
        ):
            content = self._l10n_fr_pdp_fixes_add_referenced_invoice(content, origin)
        return content, errors

    def _l10n_fr_pdp_fixes_add_referenced_invoice(self, content, origin):
        root = etree.fromstring(content)
        settlement = root.find(".//ram:ApplicableHeaderTradeSettlement", NS)
        if (
            settlement is None
            or settlement.find("ram:InvoiceReferencedDocument", NS) is not None
        ):
            return content
        reference = etree.Element(f"{{{NS['ram']}}}InvoiceReferencedDocument")
        etree.SubElement(
            reference, f"{{{NS['ram']}}}IssuerAssignedID"
        ).text = origin.name
        issue_date = etree.SubElement(
            reference, f"{{{NS['ram']}}}FormattedIssueDateTime"
        )
        date_string = etree.SubElement(
            issue_date, f"{{{NS['qdt']}}}DateTimeString", format="102"
        )
        date_string.text = origin.invoice_date.strftime("%Y%m%d")
        # Schema order: right after the monetary summation.
        totals = settlement.find(
            "ram:SpecifiedTradeSettlementHeaderMonetarySummation", NS
        )
        if totals is None:
            return content
        totals.addnext(reference)
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8")
