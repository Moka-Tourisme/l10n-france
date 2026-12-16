# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from lxml import etree

from odoo import fields
from odoo.tests import tagged

from odoo.addons.l10n_fr_pdp.tests.common import TestL10nFrPdpCommon

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",  # noqa: E501
}


@tagged("post_install", "post_install_l10n", "-at_install")
class TestEinvoice(TestL10nFrPdpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.proxy_user.company_id = cls.company
        france = cls.env.ref("base.fr")
        cls.company.write(
            {
                "account_fiscal_country_id": france.id,
                "country_id": france.id,
                "currency_id": cls.env.ref("base.EUR").id,
                "email": "info@company.frexample.com",
                "l10n_fr_pdp_annuaire_start_date": "2025-01-01",
                "l10n_fr_pdp_periodicity": "normal_monthly",
                "l10n_fr_pdp_send_to_ppf": True,
                "siret": "34057796400024",
                "vat": "FR23334175221",
            }
        )
        cls.company.invalidate_recordset(
            ["account_peppol_edi_user", "l10n_fr_f10_enable_reporting"]
        )
        cls.company._compute_account_peppol_edi_user()
        cls.company._compute_l10n_fr_f10_enable_reporting()
        cls.partner_a.invoice_edi_format = "facturx"
        cls.recipient_bank = cls.env["res.partner.bank"].create(
            {
                "acc_number": "FR7630004028379876543210943",
                "partner_id": cls.partner_fr.id,
                "allow_out_payment": True,
            }
        )
        cls.b2c_customer = cls.env["res.partner"].create(
            {
                "name": "PDP B2C Customer",
                "street": "1 rue du Client",
                "zip": "75001",
                "city": "Paris",
                "country_id": france.id,
            }
        )

    def setUp(self):
        super().setUp()
        self.service_on_invoice = self._service_tax("on_invoice")
        self.service_on_payment = self._service_tax("on_payment")
        self.goods_tax = self.percent_tax(20.0, tax_scope="consu")

    def _service_tax(self, exigibility):
        values = {"tax_scope": "service", "tax_exigibility": exigibility}
        if exigibility == "on_payment":
            values["cash_basis_transition_account_id"] = (
                self.env["account.account"]
                .create(
                    {
                        "name": "VAT to collect",
                        "code": "445730",
                        "account_type": "liability_current",
                        "reconcile": True,
                        "company_ids": [(6, 0, self.company.ids)],
                    }
                )
                .id
            )
        return self.percent_tax(20.0, **values)

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _invoice(self, tax, amount=100.0, partner=None, **kwargs):
        invoice = self._create_invoice_one_line(
            partner_id=partner or self.partner_a,
            product_id=self.product,
            price_unit=amount,
            tax_ids=tax,
            partner_bank_id=self.recipient_bank,
            narration="Test narration",
            invoice_date=fields.Date.to_date("2025-02-05"),
            invoice_date_due=fields.Date.to_date("2025-03-05"),
            post=True,
            **kwargs,
        )
        self._refresh(invoice)
        return invoice

    def _refresh(self, move):
        self.env.flush_all()
        move.is_move_sent = True
        move.company_id._compute_account_peppol_edi_user()
        move.company_id._compute_l10n_fr_f10_enable_reporting()
        move._compute_l10n_fr_pdp_has_error()
        move._compute_l10n_fr_pdp_status()

    def _pay(self, move, date, amount=None):
        payment = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create(
                {
                    "journal_id": self.company_data["default_journal_bank"].id,
                    "payment_date": fields.Date.to_date(date),
                    **({"amount": amount} if amount else {}),
                }
            )
            ._create_payments()
        )
        self._refresh(payment.move_id)

    def _credit_note(self, invoice, date="2025-02-10"):
        date = fields.Date.to_date(date)
        refund = invoice._reverse_moves([{"date": date, "invoice_date": date}])
        refund.action_post()
        self._refresh(refund)
        return refund

    def _xml(self, model, move):
        content, errors = self.env[model]._export_invoice(move)
        self.assertFalse(errors, errors)
        return etree.fromstring(content)

    def _ubl(self, move):
        return self._xml("account.edi.xml.ubl_21_fr", move)

    def _facturx(self, move):
        return self._xml("account.edi.xml.cii", move)

    def _payment_flows_amounts(self):
        """{payment date: amount} written in the payment flows of the company."""
        flows = self.env["l10n.fr.pdp.reports.flow"].search(
            [("company_id", "=", self.company.id), ("report_type", "=", "payment")]
        )
        amounts = defaultdict(float)
        for flow in flows:
            flow._build_payload()
            xml = etree.fromstring(flow.payload_id.raw)
            for payment in xml.findall("./PaymentsReport//Payment"):
                for sub in payment.findall("./SubTotals"):
                    amounts[payment.findtext("Date")] += float(sub.findtext("Amount"))
        return dict(amounts)

    # -------------------------------------------------------------------------
    # Payment of a credit note
    # -------------------------------------------------------------------------

    def test_refund_of_a_credit_note_is_deducted(self):
        """The money given back for a credit note is not new VAT collected."""
        invoice = self._invoice(self.service_on_payment, partner=self.b2c_customer)
        self._pay(invoice, "2025-02-12")
        refund = self._credit_note(invoice)
        self._pay(refund, "2025-02-20")
        self.assertEqual(
            self._payment_flows_amounts(), {"20250212": 120.0, "20250220": -120.0}
        )

    def test_partial_payments_of_an_invoice_are_unchanged(self):
        """Ordinary invoices keep Odoo's computation: 60.00 then 60.00 of 120.00."""
        invoice = self._invoice(self.service_on_payment, partner=self.b2c_customer)
        self._pay(invoice, "2025-02-12", amount=60.0)
        self._pay(invoice, "2025-02-15")
        self.assertEqual(
            self._payment_flows_amounts(), {"20250212": 60.0, "20250215": 60.0}
        )

    # -------------------------------------------------------------------------
    # Credit note in Factur-X
    # -------------------------------------------------------------------------

    def test_facturx_credit_note_cites_the_invoice(self):
        invoice = self._invoice(self.service_on_invoice)
        refund = self._credit_note(invoice)
        xml = self._facturx(refund)
        ref = xml.xpath(".//ram:InvoiceReferencedDocument", namespaces=NS)
        self.assertEqual(len(ref), 1)
        self.assertEqual(
            ref[0].findtext("ram:IssuerAssignedID", namespaces=NS), invoice.name
        )
        self.assertEqual(
            "".join(ref[0].xpath(".//*[local-name()='DateTimeString']/text()")),
            "20250205",
        )

    def test_ubl_credit_note_still_cites_the_invoice(self):
        invoice = self._invoice(self.service_on_invoice)
        ref = self._ubl(self._credit_note(invoice)).xpath(
            "./cac:BillingReference/cac:InvoiceDocumentReference/cbc:ID/text()",
            namespaces=NS,
        )
        self.assertEqual(ref, [invoice.name])

    def test_facturx_invoice_does_not_cite_anything(self):
        xml = self._facturx(self._invoice(self.service_on_invoice))
        self.assertFalse(xml.xpath(".//ram:InvoiceReferencedDocument", namespaces=NS))

    # -------------------------------------------------------------------------
    # VAT due date
    # -------------------------------------------------------------------------

    def _ubl_due_code(self, move):
        codes = self._ubl(move).xpath(
            "./cac:InvoicePeriod/cbc:DescriptionCode/text()", namespaces=NS
        )
        return codes[0] if codes else None

    def _facturx_due_codes(self, move):
        return self._facturx(move).xpath(
            ".//ram:ApplicableHeaderTradeSettlement/ram:ApplicableTradeTax"
            "/ram:DueDateTypeCode/text()",
            namespaces=NS,
        )

    def test_vat_due_on_invoice_for_services(self):
        invoice = self._invoice(self.service_on_invoice)
        self.assertEqual(self._ubl_due_code(invoice), "3")
        self.assertEqual(self._facturx_due_codes(invoice), ["5"])

    def test_vat_due_on_payment_for_services(self):
        invoice = self._invoice(self.service_on_payment)
        self.assertEqual(self._ubl_due_code(invoice), "432")
        self.assertEqual(self._facturx_due_codes(invoice), ["72"])

    def test_vat_due_date_of_goods_is_left_alone(self):
        invoice = self._invoice(self.goods_tax)
        self.assertIsNone(self._ubl_due_code(invoice))
        self.assertEqual(self._facturx_due_codes(invoice), ["5"])

    # -------------------------------------------------------------------------
    # What must not move: a simple invoice and its credit note
    # -------------------------------------------------------------------------

    def test_simple_invoice_and_credit_note_amounts(self):
        # A foreign customer: a domestic B2B invoice is not e-reported.
        invoice = self._invoice(self.goods_tax, partner=self.partner_b)
        refund = self._credit_note(invoice)
        for move, type_code in ((invoice, "380"), (refund, "381")):
            flow = move.l10n_fr_pdp_last_flow_id
            self.assertTrue(flow)
            flow._build_payload()
            xml = etree.fromstring(flow.payload_id.raw)
            node = next(
                n
                for n in xml.findall("./TransactionsReport/Invoice")
                if n.findtext("ID") == move.name
            )
            self.assertEqual(node.findtext("TypeCode"), type_code)
            sub = node.find("./TaxSubTotal")
            self.assertEqual(sub.findtext("TaxableAmount"), "100.0")
            self.assertEqual(sub.findtext("TaxAmount"), "20.0")
