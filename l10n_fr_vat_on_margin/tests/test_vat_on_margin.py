# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo import Command
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}

# The mention of the debit option, in English or in French.
DEBIT_OPTION = r"pay tax on debits|d.après les débits"


@tagged("post_install", "-at_install", "post_install_l10n")
class TestVatOnMargin(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("fr")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.company.write(
            {
                "vat": "FR23334175221",
                "street": "1 rue de la Paix",
                "zip": "75002",
                "city": "Paris",
                "email": "agence@example.com",
                "phone": "0102030405",
            }
        )
        cls.position = cls.env["account.fiscal.position"].search(
            [("company_id", "=", cls.company.id), ("vat_on_margin", "=", True)]
        )
        cls.tax_20_service = cls.env.ref(
            f"account.{cls.company.id}_tva_normale_encaissement"
        )
        cls.company.partner_id.write(
            {"peppol_eas": "0009", "peppol_endpoint": "73282932000074"}
        )
        cls.other_company = cls.setup_other_company()["company"]
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Famille Dupont",
                "country_id": cls.env.ref("base.fr").id,
                "street": "3 rue des Lilas",
                "zip": "62100",
                "city": "Calais",
                "email": "dupont@example.com",
                "peppol_eas": "0009",
                "peppol_endpoint": "73282932000074",
            }
        )

    def _invoice(self, position=None, move_type="out_invoice", amount=1200.0):
        invoice = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": self.partner.id,
                "invoice_date": "2026-12-02",
                "fiscal_position_id": position.id if position else False,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Séjour à Nice",
                            "quantity": 1,
                            "price_unit": amount,
                            "account_id": self.env.ref(
                                f"account.{self.company.id}_pcg_706"
                            ).id,
                            "tax_ids": [Command.set(self.tax_20_service.ids)],
                        }
                    )
                ],
            }
        )
        return invoice

    def _apply_position(self, invoice):
        """Remap the lines as the form does when the position is picked."""
        for line in invoice.invoice_line_ids:
            line.tax_ids = invoice.fiscal_position_id.map_tax(line.tax_ids)
            line.account_id = invoice.fiscal_position_id.map_account(line.account_id)

    def test_position_exists_and_is_flagged(self):
        self.assertEqual(len(self.position), 1)
        self.assertEqual(self.position.name, "Package, margin scheme")

    def test_sale_without_position_keeps_normal_vat(self):
        """A guided tour sold alone: 20% VAT as usual, nothing at the margin
        scheme, no legal mention."""
        invoice = self._invoice(amount=100.0)
        invoice.action_post()
        self.assertEqual(invoice.amount_tax, 20.0)
        self.assertFalse(invoice.line_ids.tax_ids.filtered("vat_on_margin"))
        self.assertFalse(
            invoice.line_ids.account_id.filtered(
                lambda a: a.code in ("706500", "706510", "445715")
            )
        )
        self.assertFalse(invoice.taxes_legal_notes)

    def test_sale_with_position_has_no_vat_and_the_mention(self):
        invoice = self._invoice(self.position)
        self._apply_position(invoice)
        invoice.action_post()
        self.assertEqual(invoice.amount_tax, 0.0)
        self.assertEqual(invoice.amount_total, 1200.0)
        self.assertTrue(invoice.line_ids.tax_ids.vat_on_margin)
        revenue = invoice.invoice_line_ids.account_id
        self.assertEqual(revenue.code, "706500")
        self.assertIn("Agences de voyages", invoice.taxes_legal_notes)
        self.assertIn("242 nonies A", invoice.taxes_legal_notes)

    def test_paying_a_margin_invoice_posts_nothing_on_vat_accounts(self):
        """The margin tax is on payment so the invoice does not carry the
        "Option to pay tax on debits" mention; paying it must not create VAT
        entries (the margin VAT is declared by the monthly entry)."""
        invoice = self._invoice(self.position)
        self._apply_position(invoice)
        invoice.action_post()
        self.assertEqual(invoice.line_ids.tax_ids.tax_exigibility, "on_payment")
        self.env["account.payment.register"].with_context(
            active_model="account.move", active_ids=invoice.ids
        ).create({"payment_date": "2026-12-05"})._create_payments()
        # A database with Enterprise leaves a bank-paid invoice "in payment".
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        caba_lines = self.env["account.move.line"].search(
            [
                ("move_id.tax_cash_basis_origin_move_id", "=", invoice.id),
                ("tax_line_id", "!=", False),
                ("balance", "!=", 0),
            ]
        )
        self.assertFalse(caba_lines)

    def _product(self, **vals):
        return self.env["product.template"].create(
            {"name": "Séjour", "type": "service", **vals}
        )

    def test_flagged_product_is_booked_on_margin_accounts(self):
        """The default category sits on the goods accounts (707000 / 607000):
        the flag alone must lead the product to the margin accounts."""
        product = self._product(vat_on_margin=True)
        accounts = product.with_company(self.company).get_product_accounts(
            fiscal_pos=self.position
        )
        self.assertEqual(accounts["income"].code, "706500")
        self.assertEqual(accounts["expense"].code, "604500")

    def test_category_flag_is_inherited_by_its_products(self):
        parent = self.env["product.category"].create(
            {"name": "Voyages", "vat_on_margin": True}
        )
        child = self.env["product.category"].create(
            {"name": "Séjours", "parent_id": parent.id}
        )
        product = self._product(categ_id=child.id)
        accounts = product.with_company(self.company).get_product_accounts(
            fiscal_pos=self.position
        )
        self.assertEqual(accounts["income"].code, "706500")

    def test_unflagged_product_and_other_positions_keep_their_accounts(self):
        goodies = self._product(type="consu").with_company(self.company)
        accounts = goodies.get_product_accounts(fiscal_pos=self.position)
        self.assertEqual(accounts["income"].code, "707000")
        self.assertEqual(accounts["expense"].code, "607000")
        flagged = self._product(vat_on_margin=True).with_company(self.company)
        plain = self.env["account.fiscal.position"].create({"name": "Autre"})
        self.assertEqual(
            flagged.get_product_accounts(fiscal_pos=plain)["income"].code, "707000"
        )
        self.assertEqual(flagged.get_product_accounts()["income"].code, "707000")

    def test_invoice_line_of_a_flagged_product_lands_on_706500(self):
        product = self._product(vat_on_margin=True).product_variant_id
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner.id,
                "invoice_date": "2026-12-02",
                "fiscal_position_id": self.position.id,
                "invoice_line_ids": [
                    Command.create(
                        {"product_id": product.id, "quantity": 1, "price_unit": 500.0}
                    )
                ],
            }
        )
        self.assertEqual(invoice.invoice_line_ids.account_id.code, "706500")

    def _render_invoice(self, invoice):
        html, _fmt = self.env["ir.actions.report"]._render_qweb_html(
            "account.report_invoice_with_payments", invoice.ids
        )
        return html.decode()

    def test_debit_option_mention_only_on_a_mixed_invoice(self):
        """A full margin invoice prints the regime mention only; the option to
        pay tax on debits belongs to the goods line at 20% of a mixed one."""
        pure = self._invoice(self.position)
        self._apply_position(pure)
        pure.action_post()
        html = self._render_invoice(pure)
        self.assertIn("Agences de voyages", html)
        self.assertNotRegex(html, DEBIT_OPTION)
        mixed = self._invoice(self.position)
        self._apply_position(mixed)
        mixed.write(
            {
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Sac de voyage",
                            "quantity": 1,
                            "price_unit": 20.0,
                            "account_id": self.env.ref(
                                f"account.{self.company.id}_pcg_707_account"
                            ).id,
                            "tax_ids": [
                                Command.set(
                                    self.env.ref(
                                        f"account.{self.company.id}_tva_normale"
                                    ).ids
                                )
                            ],
                        }
                    )
                ]
            }
        )
        mixed.action_post()
        html = self._render_invoice(mixed)
        self.assertIn("Agences de voyages", html)
        self.assertRegex(html, DEBIT_OPTION)

    def test_ubl_export_declares_category_e_with_the_legal_mention(self):
        invoice = self._invoice(self.position)
        self._apply_position(invoice)
        invoice.action_post()
        xml, errors = self.env["account.edi.xml.ubl_bis3"]._export_invoice(invoice)
        self.assertFalse(errors, errors)
        root = etree.fromstring(xml)
        category = root.xpath(
            "/*/cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory", namespaces=NS
        )
        self.assertEqual(len(category), 1)
        category = category[0]
        self.assertEqual(category.findtext("cbc:ID", namespaces=NS), "E")
        self.assertEqual(
            category.findtext("cbc:TaxExemptionReasonCode", namespaces=NS),
            "VATEX-EU-D",
        )
        reason = category.findtext("cbc:TaxExemptionReason", namespaces=NS)
        self.assertIn("Agences de voyages", reason)
        self.assertNotIn("second hand", reason)
        self.assertEqual(
            root.xpath("/*/cac:TaxTotal/cbc:TaxAmount", namespaces=NS)[0].text,
            "0.00",
        )

    def test_ubl_export_without_the_margin_tax_is_untouched(self):
        """The override must leave the standard 0% tax of the chart alone."""
        exempt = self.env.ref(f"account.{self.company.id}_tva_sale_service_0")
        self.assertFalse(exempt.vat_on_margin)
        res = self.env["account.edi.common"]._get_tax_unece_codes(
            self.partner, self.company.partner_id, exempt
        )
        self.assertNotIn("Agences", res.get("tax_exemption_reason") or "")

    def test_purchase_with_position_is_not_deductible(self):
        """The VAT of the provider is a cost: the expense account receives the
        VAT-included amount and no deductible VAT line is written."""
        bill = self.env["account.move"].create(
            {
                "move_type": "in_invoice",
                "partner_id": self.partner.id,
                "invoice_date": "2026-12-02",
                "fiscal_position_id": self.position.id,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Hôtel",
                            "quantity": 1,
                            "price_unit": 1000.0,
                            "account_id": self.env.ref(
                                f"account.{self.company.id}_pcg_604"
                            ).id,
                            "tax_ids": [
                                Command.set(
                                    self.env.ref(
                                        f"account.{self.company.id}_tva_acq_encaissement"
                                    ).ids
                                )
                            ],
                        }
                    )
                ],
            }
        )
        self._apply_position(bill)
        bill.action_post()
        self.assertEqual(bill.amount_total, 1200.0)
        expense = bill.line_ids.filtered(lambda line: line.account_id.code == "604500")
        self.assertEqual(sum(expense.mapped("debit")), 1200.0)
        self.assertFalse(
            bill.line_ids.filtered(lambda line: line.account_id.code.startswith("4456"))
        )
        self.assertTrue(bill.line_ids.tax_ids.vat_on_margin)

    def test_margin_od_tax_feeds_box_08(self):
        tax = self.company.vat_margin_tax_id
        self.assertEqual(tax.amount, 20.0)
        self.assertEqual(tax.tax_exigibility, "on_invoice")
        tax_line = tax.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        self.assertEqual(tax_line.account_id.code, "445715")
        self.assertEqual(tax_line.tag_ids.mapped("name"), ["+08_taxe"])
        base_line = tax.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "base"
        )
        self.assertEqual(sorted(base_line.tag_ids.mapped("name")), ["+08_base", "+A1"])
        refund_tax = tax.refund_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        self.assertEqual(refund_tax.tag_ids.mapped("name"), ["-08_taxe"])

    def test_company_settings_are_filled(self):
        company = self.company
        self.assertEqual(company.vat_margin_ttc_account_id.code, "706500")
        self.assertEqual(company.vat_margin_ht_account_id.code, "706510")
        self.assertEqual(company.vat_margin_journal_id.type, "general")
        self.assertEqual(company.vat_margin_tax_id.company_id, company)

    def test_existing_company_keeps_an_account_that_already_exists(self):
        """The hook for companies installed before the module reuses an account
        with the same code and does not overwrite what the user wrote in it."""
        account = self.env.ref(f"account.{self.company.id}_vat_margin_706500")
        account.name = "Mon compte voyages"
        self.env["ir.model.data"].search(
            [("model", "=", "account.account"), ("res_id", "=", account.id)]
        ).unlink()
        Template = self.env["account.chart.template"].with_company(self.company)
        data = Template._vat_margin_existing_company_data(self.company)
        self.assertEqual(data["account.account"], {})
        self.assertEqual(data["account.tax"], {}, "existing taxes are not rebuilt")
        Template._load_data(data)
        self.assertEqual(
            Template.ref("vat_margin_706500"),
            account,
        )
        self.assertEqual(account.name, "Mon compte voyages")
        self.assertEqual(
            self.env["account.account"].search_count(
                [("company_ids", "=", self.company.id), ("code", "=", "706500")]
            ),
            1,
        )

    def test_each_company_gets_its_own_data(self):
        other = self.other_company
        for company in (self.company, other):
            taxes = self.env["account.tax"].search(
                [
                    ("vat_on_margin", "=", True),
                    ("type_tax_use", "=", "sale"),
                    ("company_id", "=", company.id),
                ]
            )
            self.assertEqual(len(taxes), 1, company.name)
            self.assertEqual(company.vat_margin_tax_id.company_id, company)
            self.assertEqual(company.vat_margin_ttc_account_id.company_ids, company)

    def _import_vendor_bill(self, rate):
        """Import a UBL vendor bill of an ordinary supplier at the given rate."""
        if not self.env["res.partner"].search([("vat", "=", "FR40303265045")]):
            self.env["res.partner"].create(
                {
                    "name": "Papeterie du Port",
                    "vat": "FR40303265045",
                    "country_id": self.env.ref("base.fr").id,
                }
            )
        xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
    xmlns:cac="{NS["cac"]}" xmlns:cbc="{NS["cbc"]}">
  <cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>
  <cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>
  <cbc:ID>FA-{rate}</cbc:ID>
  <cbc:IssueDate>2026-12-01</cbc:IssueDate>
  <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
  <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyName><cbc:Name>Papeterie du Port</cbc:Name></cac:PartyName>
    <cac:PartyTaxScheme>
      <cbc:CompanyID>FR40303265045</cbc:CompanyID>
      <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
    </cac:PartyTaxScheme>
    <cac:PartyLegalEntity>
      <cbc:RegistrationName>Papeterie du Port</cbc:RegistrationName>
    </cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty><cac:Party>
    <cac:PartyLegalEntity>
      <cbc:RegistrationName>{self.company.name}</cbc:RegistrationName>
    </cac:PartyLegalEntity>
  </cac:Party></cac:AccountingCustomerParty>
  <cac:TaxTotal>
    <cbc:TaxAmount currencyID="EUR">{rate}</cbc:TaxAmount>
    <cac:TaxSubtotal>
      <cbc:TaxableAmount currencyID="EUR">100.00</cbc:TaxableAmount>
      <cbc:TaxAmount currencyID="EUR">{rate}</cbc:TaxAmount>
      <cac:TaxCategory>
        <cbc:ID>S</cbc:ID>
        <cbc:Percent>{rate}</cbc:Percent>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:TaxCategory>
    </cac:TaxSubtotal>
  </cac:TaxTotal>
  <cac:LegalMonetaryTotal>
    <cbc:PayableAmount currencyID="EUR">100.00</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>
  <cac:InvoiceLine>
    <cbc:ID>1</cbc:ID>
    <cbc:InvoicedQuantity unitCode="C62">1</cbc:InvoicedQuantity>
    <cbc:LineExtensionAmount currencyID="EUR">100.00</cbc:LineExtensionAmount>
    <cac:Item>
      <cbc:Name>Ramettes de papier</cbc:Name>
      <cac:ClassifiedTaxCategory>
        <cbc:ID>S</cbc:ID>
        <cbc:Percent>{rate}</cbc:Percent>
        <cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme>
      </cac:ClassifiedTaxCategory>
    </cac:Item>
    <cac:Price><cbc:PriceAmount currencyID="EUR">100.00</cbc:PriceAmount></cac:Price>
  </cac:InvoiceLine>
</Invoice>"""
        attachment = self.env["ir.attachment"].create(
            {"name": "bill.xml", "raw": xml.encode(), "mimetype": "application/xml"}
        )
        return (
            self.company_data["default_journal_purchase"]
            .with_context(default_move_type="in_invoice")
            ._create_document_from_attachment(attachment.ids)
        )

    def test_imported_vendor_bill_keeps_deductible_vat(self):
        """An imported bill outside the margin scheme never gets one of its
        non-deductible taxes: they used to come first in the tax search."""
        for rate in (20, 10, 5.5):
            bill = self._import_vendor_bill(rate)
            taxes = bill.invoice_line_ids.tax_ids
            self.assertEqual(taxes.mapped("amount"), [rate])
            self.assertFalse(taxes.vat_on_margin, taxes.name)

    def test_margin_position_still_maps_to_non_deductible_vat(self):
        """The order of the taxes does not change what the position maps."""
        tax = self.env.ref(f"account.{self.company.id}_tva_acq_encaissement")
        mapped = self.position.map_tax(tax)
        self.assertTrue(mapped.vat_on_margin)
        self.assertEqual(mapped.amount, 20)
