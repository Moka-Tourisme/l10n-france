# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "France - VAT on Margin (Travel Agencies)",
    "summary": "Margin scheme for French travel agencies: taxes, accounts, "
    "fiscal position and electronic invoicing legal mention",
    "version": "18.0.2.2.0",
    "category": "Accounting/Localizations",
    "author": "Moka Tourisme,Odoo Community Association (OCA)",
    "website": "https://github.com/OCA/l10n-france",
    "license": "AGPL-3",
    "depends": [
        "l10n_fr_account",
        "account_edi_ubl_cii_tax_extension",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/vat_margin_period_security.xml",
        "views/account_tax_views.xml",
        "views/account_fiscal_position_views.xml",
        "views/product_views.xml",
        "views/res_config_settings_views.xml",
        "views/vat_margin_period_views.xml",
        "report/vat_margin_period_report.xml",
        "report/vat_margin_period_templates.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
