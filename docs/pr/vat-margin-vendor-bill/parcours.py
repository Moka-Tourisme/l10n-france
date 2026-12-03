"""Replay of the captures: an electronic vendor bill of an ordinary supplier
keeps a deductible VAT. Target read from the environment.

It uploads a UBL bill at 20% from the vendor bills list, as a user would, and
checks the tax of its line.
"""

import os
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

URL = os.environ.get("PARCOURS_URL", "http://localhost:8155")
DB = os.environ.get("PARCOURS_DB", "vat-bill")
LOGIN = os.environ.get("PARCOURS_LOGIN", "admin")
PASSWORD = os.environ.get("PARCOURS_PASSWORD", "admin")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
NAME = sys.argv[2] if len(sys.argv) > 2 else "facture-importee-apres.png"

UBL = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
<cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0</cbc:CustomizationID>
<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>
<cbc:ID>FA-PAPETERIE-%(tag)s</cbc:ID>
<cbc:IssueDate>2026-12-01</cbc:IssueDate>
<cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
<cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
<cac:AccountingSupplierParty><cac:Party>
<cac:PartyName><cbc:Name>Papeterie du Port</cbc:Name></cac:PartyName>
<cac:PartyTaxScheme><cbc:CompanyID>FR40303265045</cbc:CompanyID>
<cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:PartyTaxScheme>
<cac:PartyLegalEntity><cbc:RegistrationName>Papeterie du Port</cbc:RegistrationName>
</cac:PartyLegalEntity></cac:Party></cac:AccountingSupplierParty>
<cac:AccountingCustomerParty><cac:Party><cac:PartyLegalEntity>
<cbc:RegistrationName>Agence</cbc:RegistrationName>
</cac:PartyLegalEntity></cac:Party></cac:AccountingCustomerParty>
<cac:TaxTotal><cbc:TaxAmount currencyID="EUR">20.00</cbc:TaxAmount>
<cac:TaxSubtotal><cbc:TaxableAmount currencyID="EUR">100.00</cbc:TaxableAmount>
<cbc:TaxAmount currencyID="EUR">20.00</cbc:TaxAmount>
<cac:TaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20</cbc:Percent>
<cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:TaxCategory>
</cac:TaxSubtotal></cac:TaxTotal>
<cac:LegalMonetaryTotal><cbc:LineExtensionAmount currencyID="EUR">100.00</cbc:LineExtensionAmount>
<cbc:TaxExclusiveAmount currencyID="EUR">100.00</cbc:TaxExclusiveAmount>
<cbc:TaxInclusiveAmount currencyID="EUR">120.00</cbc:TaxInclusiveAmount>
<cbc:PayableAmount currencyID="EUR">120.00</cbc:PayableAmount></cac:LegalMonetaryTotal>
<cac:InvoiceLine><cbc:ID>1</cbc:ID>
<cbc:InvoicedQuantity unitCode="C62">1</cbc:InvoicedQuantity>
<cbc:LineExtensionAmount currencyID="EUR">100.00</cbc:LineExtensionAmount>
<cac:Item><cbc:Name>Ramettes de papier</cbc:Name>
<cac:ClassifiedTaxCategory><cbc:ID>S</cbc:ID><cbc:Percent>20</cbc:Percent>
<cac:TaxScheme><cbc:ID>VAT</cbc:ID></cac:TaxScheme></cac:ClassifiedTaxCategory></cac:Item>
<cac:Price><cbc:PriceAmount currencyID="EUR">100.00</cbc:PriceAmount></cac:Price>
</cac:InvoiceLine></Invoice>
"""

xml_path = os.path.join(tempfile.mkdtemp(), "facture-papeterie.xml")
with open(xml_path, "w", encoding="utf-8") as f:
    f.write(UBL % {"tag": time.strftime("%Y%m%d%H%M%S")})

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="fr-FR")
    page.goto(f"{URL}/web/login?db={DB}")
    page.fill("input[name=login]", LOGIN)
    page.fill("input[name=password]", PASSWORD)
    page.press("input[name=password]", "Enter")
    page.wait_for_selector(".o_navbar, .o_home_menu", timeout=60000)

    # 1. Accounting > Vendors > Bills, Upload: the electronic bill of an
    # ordinary supplier, outside the margin scheme.
    page.goto(f"{URL}/odoo/action-account.action_move_in_invoice_type")
    page.wait_for_selector(".o_list_view, .o_kanban_view", timeout=60000)
    page.locator("input.o_input_file, input[type=file]").first.set_input_files(xml_path)
    page.wait_for_selector(".o_form_view .o_field_widget[name=invoice_line_ids]")
    page.wait_for_timeout(1500)

    # 2. The line keeps a deductible VAT, never a margin scheme one.
    taxes = page.locator(
        ".o_field_widget[name=invoice_line_ids] td[name=tax_ids]"
    ).first.inner_text()
    page.screenshot(path=os.path.join(OUT, NAME))
    print("tax of the imported line:", taxes.strip())
    assert "20" in taxes, taxes
    assert "non déductible" not in taxes and "Non-deductible" not in taxes, taxes
    browser.close()
