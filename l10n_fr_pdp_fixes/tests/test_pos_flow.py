# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import unittest
from collections import defaultdict
from unittest.mock import patch

from lxml import etree

from odoo import Command, fields
from odoo.modules.registry import Registry
from odoo.tests import tagged
from odoo.tests.common import get_db_name

from odoo.addons.point_of_sale.tests.common import TestPoSCommon


def _has_pos_reporting():
    """The POS entries only reach the e-reporting with `l10n_fr_pdp_pos`."""
    registry = Registry(get_db_name())
    return "account.move" in registry and hasattr(
        registry["account.move"], "_l10n_fr_pdp_reports_pos_is_transaction_entry"
    )


@tagged("post_install", "post_install_l10n", "-at_install")
class TestPosFlow(TestPoSCommon):
    """Flow 10 of a real, closed POS session."""

    @classmethod
    def setUpClass(cls):
        if not _has_pos_reporting():
            raise unittest.SkipTest("l10n_fr_pdp_pos is not installed")
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=[cls.company.id])
        )
        cls.startClassPatcher(
            patch(
                "odoo.addons.l10n_fr_pdp.models.res_company.ResCompany."
                "_compute_l10n_fr_f10_enable_reporting",
                lambda companies: companies.write(
                    {"l10n_fr_f10_enable_reporting": True}
                ),
            )
        )
        france = cls.env.ref("base.fr")
        cls.company.write(
            {
                "account_fiscal_country_id": france.id,
                "country_id": france.id,
                "currency_id": cls.env.ref("base.EUR").id,
                "email": "pos-company@example.com",
                "l10n_fr_pdp_annuaire_start_date": "2025-01-01",
                "l10n_fr_pdp_periodicity": "normal_monthly",
                "l10n_fr_pdp_send_to_ppf": True,
                "name": "PDP POS Company",
                "siret": "34057796400024",
                "vat": "FR23334175221",
            }
        )
        cls.company.partner_id.write(
            {
                "country_id": france.id,
                "street": "1 rue du POS",
                "zip": "75001",
                "city": "Paris",
                "vat": "FR23334175221",
            }
        )
        cls.currency_pricelist.currency_id = cls.company.currency_id
        cls.company._compute_l10n_fr_f10_enable_reporting()
        cls.tax_group = cls.env["account.tax.group"].search(
            [("country_id", "=", france.id)], limit=1
        ) or cls.env["account.tax.group"].create(
            {"name": "France VAT", "country_id": france.id}
        )
        cls.product_20_incl = cls._make_product("Visit 20 incl", 45.0, 20, True)
        cls.product_10_incl = cls._make_product("Meal 10 incl", 12.99, 10, True)
        cls.product_20_excl = cls._make_product("Guide 20 excl", 100.0, 20, False)

    @classmethod
    def _make_product(cls, name, price, rate, price_include):
        repartition = [
            Command.create({"repartition_type": "base"}),
            Command.create(
                {"repartition_type": "tax", "account_id": cls.tax_received_account.id}
            ),
        ]
        tax = cls.env["account.tax"].create(
            {
                "name": f"POS {name}",
                "amount": rate,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "price_include_override": (
                    "tax_included" if price_include else "tax_excluded"
                ),
                "company_id": cls.company.id,
                "tax_group_id": cls.tax_group.id,
                "tax_scope": "service",
                "invoice_repartition_line_ids": repartition,
                "refund_repartition_line_ids": repartition,
            }
        )
        return cls.create_product(
            name,
            cls.categ_basic,
            price,
            tax_ids=tax.ids,
            sale_account=cls.sale_account,
        )

    def setUp(self):
        super().setUp()
        self.config = self.basic_config

    # -------------------------------------------------------------------------
    # Helpers
    # -------------------------------------------------------------------------

    def _close_session(self, orders):
        """Sell, then close the session: the entry is the one reported."""
        today = fields.Date.to_date("2025-09-03")
        with (
            patch("odoo.fields.Date.context_today", return_value=today),
            patch("odoo.fields.Date.today", return_value=today),
            patch(
                "odoo.fields.Datetime.now",
                return_value=fields.Datetime.to_datetime("2025-09-03 12:00:00"),
            ),
        ):
            session = self.open_new_session()
            self.env["pos.order"].sync_from_ui(
                [self.create_ui_order_data(lines) for lines in orders]
            )
            session.action_pos_session_validate()
        return session.move_id

    def _booked(self, move):
        """{VAT rate: [base, VAT]} read in the accounting entry itself."""
        booked = defaultdict(lambda: [0.0, 0.0])
        for line in move.line_ids:
            if line.display_type == "product":
                for tax in line.tax_ids:
                    booked[tax.amount][0] -= line.balance
            if line.tax_line_id:
                booked[line.tax_line_id.amount][1] -= line.balance
        return {rate: [round(v, 2) for v in values] for rate, values in booked.items()}

    def _declared(self, move):
        """{VAT rate: [base, VAT]} written in the real Flow 10 file."""
        flow = move.l10n_fr_pdp_last_flow_id
        flow._build_payload()
        xml = etree.fromstring(flow.payload_id.raw)
        declared = defaultdict(lambda: [0.0, 0.0])
        for sub in xml.findall("./TransactionsReport/Transactions/TaxSubtotal"):
            rate = float(sub.findtext("TaxPercent"))
            declared[rate][0] += float(sub.findtext("TaxableAmount"))
            declared[rate][1] += float(sub.findtext("TaxTotal"))
        return {
            rate: [round(v, 2) for v in values] for rate, values in declared.items()
        }

    def _assert_declared_is_booked(self, move, expected):
        self.assertEqual(self._booked(move), expected, "accounting entry")
        self.assertEqual(self._declared(move), expected, "Flow 10")

    # -------------------------------------------------------------------------
    # Tests
    # -------------------------------------------------------------------------

    def test_tax_included_price_is_not_taxed_twice(self):
        """45.00 incl. VAT 20% is 37.50 + 7.50, not 31.25 + 6.25."""
        move = self._close_session([[(self.product_20_incl, 1)]])
        self._assert_declared_is_booked(move, {20.0: [37.5, 7.5]})

    def test_two_rates_tax_included_and_excluded_with_discount(self):
        move = self._close_session(
            [
                [(self.product_20_incl, 1), (self.product_10_incl, 2)],
                # 7 x 12.99: the rounding differs between the line and the entry.
                [(self.product_10_incl, 7)],
                [{"product": self.product_20_excl, "quantity": 3, "discount": 10.0}],
            ]
        )
        self.assertEqual(
            self._booked(move),
            {20.0: [307.5, 61.5], 10.0: [106.28, 10.63]},
        )
        self._assert_declared_is_booked(move, self._booked(move))

    def test_refund_is_deducted(self):
        """A refund of 45.00 incl. VAT mixed with sales lowers the declaration."""
        move = self._close_session(
            [
                [(self.product_20_incl, 3), (self.product_10_incl, 4)],
                [(self.product_20_incl, -1)],
                [(self.product_10_incl, -1), (self.product_20_excl, 1)],
            ]
        )
        self.assertEqual(
            self._booked(move),
            {20.0: [175.0, 35.0], 10.0: [35.43, 3.54]},
        )
        self._assert_declared_is_booked(move, self._booked(move))

    def test_refund_only_session(self):
        move = self._close_session([[(self.product_20_incl, -1)]])
        self._assert_declared_is_booked(move, {20.0: [-37.5, -7.5]})
