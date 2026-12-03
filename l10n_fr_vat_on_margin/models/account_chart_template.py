# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, models

from odoo.addons.account.models.chart_template import template

LEGAL_NOTE = (
    "<p>Régime particulier - Agences de voyages "
    "(art. 266-1-e et 242 nonies A, annexe II CGI)</p>"
)

# Accounts the margin scheme needs, as {xmlid: (code, account_type, name, name fr)}.
VAT_MARGIN_ACCOUNTS = {
    "vat_margin_706500": (
        "706500",
        "income",
        "Travel sales under the margin scheme (VAT incl.)",
        "Voyages, régime de la marge (TTC)",
    ),
    "vat_margin_706510": (
        "706510",
        "income",
        "Margin under the margin scheme (VAT excl.)",
        "Marge HT, régime de la marge",
    ),
    "vat_margin_604500": (
        "604500",
        "expense",
        "Travel purchases under the margin scheme (VAT incl.)",
        "Achats de voyages, régime de la marge (TTC)",
    ),
    "vat_margin_445715": (
        "445715",
        "liability_current",
        "VAT collected on margin",
        "TVA collectée sur marge",
    ),
}

# Non-deductible purchase taxes: {suffix: (rate, group xmlid, source tax xmlid)}.
VAT_MARGIN_PURCHASE_TAXES = {
    "20": (20.0, "tax_group_tva_20", "tva_acq_encaissement"),
    "10": (10.0, "tax_group_tva_10", "tva_acq_intermediaire_encaissement"),
    "55": (5.5, "tax_group_tva_55", "tva_acq_encaissement_reduite"),
}
VAT_MARGIN_PURCHASE_LABEL_FR = {"20": "20 %", "10": "10 %", "55": "5,5 %"}
VAT_MARGIN_PURCHASE_LABEL_EN = {"20": "20%", "10": "10%", "55": "5.5%"}

# Sale taxes the fiscal position replaces by the 0% margin tax.
VAT_MARGIN_SALE_SOURCES = (
    "tva_normale_encaissement",
    "tva_intermediaire_encaissement",
    "tva_reduite_encaissement",
)

TAX_OD_XMLID = "vat_margin_tax_od"
TAX_SALE_XMLID = "vat_margin_tax_sale_0"
TAX_GROUP_XMLID = "vat_margin_tax_group"
FISCAL_POSITION_XMLID = "vat_margin_fiscal_position"

# The taxes of the margin scheme come after those of the French chart (9 to 11):
# the import of an electronic invoice takes the first tax of the right rate, and
# an ordinary vendor bill must not get a non-deductible one.
VAT_MARGIN_TAX_SEQUENCE = 50


class AccountChartTemplate(models.AbstractModel):
    _inherit = "account.chart.template"

    @template("fr", "account.account")
    def _get_fr_vat_margin_account_account(self):
        return {
            xmlid: {
                "name": name,
                "name@fr": name_fr,
                "code": code,
                "account_type": account_type,
                "reconcile": False,
                **(
                    {"tag_ids": "account.account_tag_operating"}
                    if account_type != "liability_current"
                    else {}
                ),
            }
            for xmlid, (
                code,
                account_type,
                name,
                name_fr,
            ) in VAT_MARGIN_ACCOUNTS.items()
        }

    @template("fr", "account.tax.group")
    def _get_fr_vat_margin_account_tax_group(self):
        return {
            TAX_GROUP_XMLID: {
                "name": "Special regime for travel agencies",
                "name@fr": "Régime particulier agences de voyages",
                "country_id": "base.fr",
                "tax_receivable_account_id": "pcg_44567",
                "tax_payable_account_id": "pcg_44551",
            },
        }

    @template("fr", "account.tax")
    def _get_fr_vat_margin_account_tax(self):
        data = {
            TAX_SALE_XMLID: {
                "name": "0% Margin scheme (travel)",
                "name@fr": "0 % régime de la marge (voyages)",
                "description": "0% Margin scheme",
                "description@fr": "0 % marge",
                "invoice_label": "Margin scheme",
                "invoice_label@fr": "Régime de la marge",
                "amount": 0.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "tax_scope": "service",
                "tax_group_id": TAX_GROUP_XMLID,
                "tax_exigibility": "on_payment",
                "cash_basis_transition_account_id": "pcg_44574",
                "vat_on_margin": True,
                "ubl_cii_tax_category_code": "E",
                "ubl_cii_tax_exemption_reason_code": "VATEX_EU_D",
                "invoice_legal_notes": LEGAL_NOTE,
            },
            "vat_margin_tax_purchase_0": {
                "name": "0% Margin scheme (supplier without VAT)",
                "name@fr": "0 % régime de la marge (prestataire sans TVA)",
                "description": "0% Margin scheme",
                "description@fr": "0 % marge",
                "amount": 0.0,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "tax_scope": "service",
                "tax_group_id": "tax_group_tva_0",
                "vat_on_margin": True,
            },
            TAX_OD_XMLID: {
                "name": "20% VAT on margin (journal entry)",
                "name@fr": "TVA 20 % sur marge (OD)",
                "description": "20% VAT on margin",
                "description@fr": "TVA 20 % sur marge",
                "invoice_label": "VAT on margin",
                "invoice_label@fr": "TVA sur marge",
                "amount": 20.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "tax_scope": "service",
                "tax_group_id": "tax_group_tva_20",
                "tax_exigibility": "on_invoice",
                "repartition_line_ids": [
                    Command.create(
                        {
                            "document_type": "invoice",
                            "repartition_type": "base",
                            "tag_ids": "+A1||+08_base",
                        }
                    ),
                    Command.create(
                        {
                            "document_type": "invoice",
                            "repartition_type": "tax",
                            "account_id": "vat_margin_445715",
                            "tag_ids": "+08_taxe",
                        }
                    ),
                    Command.create(
                        {
                            "document_type": "refund",
                            "repartition_type": "base",
                            "tag_ids": "-A1||-08_base",
                        }
                    ),
                    Command.create(
                        {
                            "document_type": "refund",
                            "repartition_type": "tax",
                            "account_id": "vat_margin_445715",
                            "tag_ids": "-08_taxe",
                        }
                    ),
                ],
            },
        }
        self._deref_account_tags("fr", {TAX_OD_XMLID: data[TAX_OD_XMLID]})
        for suffix, (rate, group, _source) in VAT_MARGIN_PURCHASE_TAXES.items():
            label_en = VAT_MARGIN_PURCHASE_LABEL_EN[suffix]
            label_fr = VAT_MARGIN_PURCHASE_LABEL_FR[suffix]
            data[f"vat_margin_tax_purchase_{suffix}"] = {
                "name": f"{label_en} Non-deductible (margin scheme)",
                "name@fr": f"{label_fr} non déductible (régime de la marge)",
                "description": f"{label_en} Non-deductible",
                "description@fr": f"{label_fr} non déductible",
                "amount": rate,
                "amount_type": "percent",
                "type_tax_use": "purchase",
                "tax_scope": "service",
                "tax_group_id": group,
                "vat_on_margin": True,
            }
        for values in data.values():
            values["sequence"] = VAT_MARGIN_TAX_SEQUENCE
        return data

    @template("fr", "account.fiscal.position")
    def _get_fr_vat_margin_account_fiscal_position(self):
        tax_ids = [
            Command.create(
                {"tax_src_id": source, "tax_dest_id": TAX_SALE_XMLID},
            )
            for source in VAT_MARGIN_SALE_SOURCES
        ]
        tax_ids += [
            Command.create(
                {
                    "tax_src_id": source,
                    "tax_dest_id": f"vat_margin_tax_purchase_{suffix}",
                },
            )
            for suffix, (_rate, _group, source) in VAT_MARGIN_PURCHASE_TAXES.items()
        ]
        return {
            FISCAL_POSITION_XMLID: {
                "name": "Package, margin scheme",
                "name@fr": "Forfait, régime de la marge",
                "vat_on_margin": True,
                "tax_ids": tax_ids,
                "account_ids": [
                    Command.create(
                        {
                            "account_src_id": "pcg_706",
                            "account_dest_id": "vat_margin_706500",
                        }
                    ),
                    Command.create(
                        {
                            "account_src_id": "pcg_604",
                            "account_dest_id": "vat_margin_604500",
                        }
                    ),
                ],
            },
        }

    def _post_load_data(self, template_code, company, template_data):
        res = super()._post_load_data(template_code, company, template_data)
        if template_code == "fr":
            self._vat_margin_set_company_defaults(company or self.env.company)
        return res

    def _vat_margin_set_company_defaults(self, company):
        """Fill the margin settings of the company, never overwriting a choice."""
        Template = self.with_company(company)
        defaults = {
            "vat_margin_ttc_account_id": Template.ref(
                "vat_margin_706500", raise_if_not_found=False
            ),
            "vat_margin_ht_account_id": Template.ref(
                "vat_margin_706510", raise_if_not_found=False
            ),
            "vat_margin_tax_id": Template.ref(TAX_OD_XMLID, raise_if_not_found=False),
            "vat_margin_journal_id": self.env["account.journal"].search(
                [("company_id", "=", company.id), ("type", "=", "general")],
                order="sequence, id",
                limit=1,
            ),
        }
        company.write(
            {
                fname: record.id
                for fname, record in defaults.items()
                if record and not company[fname]
            }
        )

    def _vat_margin_existing_company_data(self, company):
        """Data for a company that loaded the French chart before the module.

        Accounts whose code already exists are kept as they are: they get the
        xmlid the data refers to, without being overwritten.
        """
        Template = self.with_company(company)
        wanted = {
            "account.account": Template._get_fr_vat_margin_account_account(),
            "account.tax.group": Template._get_fr_vat_margin_account_tax_group(),
            "account.tax": Template._get_fr_vat_margin_account_tax(),
            "account.fiscal.position": (
                Template._get_fr_vat_margin_account_fiscal_position()
            ),
        }
        Account = self.env["account.account"].with_company(company)
        for xmlid in list(wanted["account.account"]):
            if Template.ref(xmlid, raise_if_not_found=False):
                continue
            code = wanted["account.account"][xmlid]["code"]
            existing = Account.search([("code", "=", code)], limit=1)
            if existing:
                self.env["ir.model.data"]._update_xmlids(
                    [
                        {
                            "xml_id": f"account.{company.id}_{xmlid}",
                            "record": existing,
                            "noupdate": True,
                        }
                    ]
                )
        # Only what is missing is created: a second run (reinstall) must not
        # stack repartition lines on a tax that already exists.
        for records in wanted.values():
            for xmlid in list(records):
                if Template.ref(xmlid, raise_if_not_found=False):
                    del records[xmlid]
        # A record the user already removed from the French chart is not rebuilt.
        for position in wanted["account.fiscal.position"].values():
            position["tax_ids"] = [
                command
                for command in position["tax_ids"]
                if Template.ref(command[2]["tax_src_id"], raise_if_not_found=False)
            ]
            position["account_ids"] = [
                command
                for command in position["account_ids"]
                if Template.ref(command[2]["account_src_id"], raise_if_not_found=False)
            ]
        return wanted
