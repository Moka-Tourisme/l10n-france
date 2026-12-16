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
        # VAT on payment (cash basis) and VAT on debits, for the payments report.
        pay = "on_payment"
        cls.pay_20_incl = cls._make_product("Pay 20 incl", 45.0, 20, True, pay)
        cls.pay_10_incl = cls._make_product("Pay 10 incl", 22.0, 10, True, pay)
        cls.pay_10_incl_45 = cls._make_product("Pay 10 incl 45", 45.0, 10, True, pay)
        cls.pay_20_excl = cls._make_product("Pay 20 excl", 100.0, 20, False, pay)
        cls.tip = cls.create_product("Tip", cls.categ_basic, 5.0)
        cls.debit_20_excl = cls._make_product(
            "Debit 20 excl", 50.0, 20, False, "on_invoice"
        )

    @classmethod
    def _make_product(cls, name, price, rate, price_include, exigibility=None):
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
                **({"tax_exigibility": exigibility} if exigibility else {}),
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

    def _close_session(self, orders, later=None):
        """Sell, then close the session: the entry is the one reported.

        An order is a list of lines, or a dict with `lines` and optionally
        `payments` [(method, amount)], `customer` and `invoiced`.
        """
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
            data = []
            for order in orders:
                order = order if isinstance(order, dict) else {"lines": order}
                data.append(
                    self.create_ui_order_data(
                        order["lines"],
                        customer=order.get("customer", False),
                        is_invoiced=order.get("invoiced", False),
                        payments=order.get("payments"),
                    )
                )
            self.env["pos.order"].sync_from_ui(data)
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

    def _payment_moves(self, move):
        """The payment entries reconciled with the closing entry."""
        receivable = move.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        partials = receivable.matched_debit_ids | receivable.matched_credit_ids
        paid = (partials.debit_move_id | partials.credit_move_id).move_id - move
        return paid.filtered(lambda m: m.l10n_fr_pdp_flow_10_report_type == "payment")

    def _declared_payments(self, move):
        """{(date, VAT rate): amount} written in the real payments file."""
        declared = defaultdict(float)
        payments = self._payment_moves(move)
        for flow in payments.l10n_fr_pdp_last_flow_id:
            flow._build_payload(
                payments.filtered_domain([("l10n_fr_pdp_last_flow_id", "=", flow.id)])
            )
            xml = etree.fromstring(flow.payload_id.raw)
            for node in xml.iterfind(".//PaymentsReport//Payment"):
                for sub in node.iterfind("SubTotals"):
                    key = (node.findtext("Date"), float(sub.findtext("TaxPercent")))
                    declared[key] += float(sub.findtext("Amount"))
        return {key: round(value, 2) for key, value in declared.items()}

    def _collected(self, move, date="20250903"):
        """{rate: amount} per day, summed over the days: what the file must say."""
        collected = defaultdict(float)
        for (_day, rate), amount in self._declared_payments(move).items():
            collected[rate] += amount
        return {rate: round(amount, 2) for rate, amount in collected.items()}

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

    # -------------------------------------------------------------------------
    # Payment methods that identify the customer
    # -------------------------------------------------------------------------

    def test_payment_of_an_identified_customer_is_not_a_refund(self):
        """45.00 paid with an identified method: 37.50 + 7.50, nothing at 0%."""
        move = self._close_session([self._identified([(self.product_20_incl, 1)])])
        self._assert_declared_is_booked(move, {20.0: [37.5, 7.5]})

    def test_identified_payment_mixed_with_cash_and_a_refund(self):
        """Identified and anonymous payments together, a real refund deducted."""
        move = self._close_session(
            [
                self._identified([(self.product_20_incl, 3)]),
                [(self.product_20_incl, 1), (self.product_20_excl, 1)],
                [(self.product_20_incl, -1)],
                self._identified([(self.product_20_incl, -1)]),
            ]
        )
        self._assert_declared_is_booked(move, {20.0: [175.0, 35.0]})

    def test_identified_payment_of_an_order_split_with_cash(self):
        move = self._close_session(
            [
                {
                    "lines": [(self.product_20_incl, 1)],
                    "customer": self._customer(),
                    "payments": [(self.bank_split_pm1, 20.0), (self.cash_pm1, 25.0)],
                }
            ]
        )
        self._assert_declared_is_booked(move, {20.0: [37.5, 7.5]})

    def test_invoiced_order_with_an_identified_payment(self):
        """The sale is on the invoice: the closing entry declares nothing."""
        order = self._identified([(self.product_20_incl, 1)])
        move = self._close_session([dict(order, invoiced=True)])
        summary = self.env["pdp.flow.10.xml.builder"]._get_tax_summary(move.line_ids)
        self.assertEqual(summary["taxable_amount_total"], 0.0)

    def _customer(self):
        return self.env["res.partner"].create(
            {"name": "POS customer", "country_id": self.env.ref("base.fr").id}
        )

    def _identified(self, lines):
        """An order paid in full with a method that identifies the customer."""
        return {
            "lines": lines,
            "customer": self._customer(),
            "payments": [
                (self.bank_split_pm1, sum(p.lst_price * qty for p, qty in lines))
            ],
        }

    # -------------------------------------------------------------------------
    # Payments of a POS session (VAT on payment)
    # -------------------------------------------------------------------------

    def test_payment_after_a_refund_is_the_money_collected(self):
        """120.00 collected (165.00 sold, 45.00 refunded), not 87.27."""
        move = self._close_session(
            [[(self.pay_20_incl, 1), (self.pay_20_excl, 1)], [(self.pay_20_incl, -1)]]
        )
        self.assertEqual(self._declared_payments(move), {("20250903", 20.0): 120.0})

    def test_payment_of_a_refund_only_session(self):
        """Money given back: -45.00, with the sign and without a division by 0."""
        move = self._close_session([[(self.pay_20_incl, -1)]])
        self.assertEqual(self._declared_payments(move), {("20250903", 20.0): -45.0})

    def test_payment_when_refunds_cancel_the_sales(self):
        """Nothing collected net: no division by zero, nothing lost per rate."""
        move = self._close_session([[(self.pay_20_incl, 1)], [(self.pay_20_incl, -1)]])
        self.assertEqual(sum(self._declared_payments(move).values()), 0.0)

    def test_payment_when_a_refund_at_another_rate_cancels_the_sale(self):
        """+45.00 paid by card at 20%, -45.00 given back in cash at 10%."""
        move = self._close_session(
            [
                {
                    "lines": [(self.pay_20_incl, 1)],
                    "payments": [(self.bank_pm1, 45.0)],
                },
                {
                    "lines": [(self.pay_10_incl_45, -1)],
                    "payments": [(self.cash_pm1, -45.0)],
                },
            ]
        )
        self.assertEqual(self._collected(move), {20.0: 45.0, 10.0: -45.0})

    def test_payment_with_two_methods_and_two_rates(self):
        """Cash 100.00 + card 87.00 for 165.00 at 20% and 22.00 at 10%."""
        lines = [(self.pay_20_incl, 1), (self.pay_10_incl, 1), (self.pay_20_excl, 1)]
        move = self._close_session(
            [
                {
                    "lines": lines,
                    "payments": [(self.cash_pm1, 100.0), (self.bank_pm1, 87.0)],
                }
            ]
        )
        self.assertEqual(self._collected(move), {20.0: 165.0, 10.0: 22.0})

    def test_payment_of_a_customer_account_sale_on_another_day(self):
        """Cash 100.00 the day of the sale, 65.00 paid later by the customer."""
        customer = self.env["res.partner"].create({"name": "POS customer"})
        lines = [(self.pay_20_incl, 1), (self.pay_20_excl, 1)]
        move = self._close_session(
            [
                {
                    "lines": lines,
                    "customer": customer,
                    "payments": [(self.cash_pm1, 100.0), (self.pay_later_pm, 65.0)],
                }
            ]
        )
        # The sale is declared once, in full, whatever stays on the account.
        self._assert_declared_is_booked(move, {20.0: [137.5, 27.5]})
        self._pay_customer_account(move, customer, 65.0, "2025-09-10")
        self.assertEqual(
            self._declared_payments(move),
            {("20250903", 20.0): 100.0, ("20250910", 20.0): 65.0},
        )

    def test_payment_of_mixed_vat_on_payment_and_on_debits(self):
        """Fully paid 45.00 + 60.00: only the 45.00 of the cash basis is reported."""
        move = self._close_session([[(self.pay_20_incl, 1), (self.debit_20_excl, 1)]])
        self.assertEqual(self._declared_payments(move), {("20250903", 20.0): 45.0})

    def test_payment_with_a_tip(self):
        """The tip is in the entry and in the money, but it carries no VAT."""
        move = self._close_session([[(self.pay_20_incl, 1), (self.tip, 1)]])
        self.assertEqual(self._declared_payments(move), {("20250903", 20.0): 45.0})

    def test_payment_of_orders_invoiced_from_the_pos(self):
        """45.00 paid on an invoice + 120.00 on the session: 165.00 collected."""
        customer = self.env["res.partner"].create(
            {"name": "POS customer", "country_id": self.env.ref("base.fr").id}
        )
        move = self._close_session(
            [
                {
                    "lines": [(self.pay_20_incl, 1)],
                    "customer": customer,
                    "invoiced": True,
                },
                [(self.pay_20_excl, 1)],
            ]
        )
        invoices = (
            self.env["pos.order"]
            .search([("session_id", "=", move.pos_session_ids.id)])
            .account_move
        )
        flows = (invoices | self._payment_moves(move)).l10n_fr_pdp_last_flow_id
        self.assertEqual(sorted(invoices.mapped("amount_total")), [45.0])
        self.assertEqual(self._declared_payments(move), {("20250903", 20.0): 165.0})
        self.assertTrue(flows)

    def test_payment_with_cash_rounding(self):
        """12.99 incl. VAT paid 13.00 in cash: the 0.01 of rounding carries no VAT."""
        rounding = self.env["account.cash.rounding"].create(
            {
                "name": "0.05",
                "rounding": 0.05,
                "strategy": "add_invoice_line",
                "profit_account_id": self.sale_account.id,
                "loss_account_id": self.sale_account.id,
                "rounding_method": "HALF-UP",
            }
        )
        self.config.write({"cash_rounding": True, "rounding_method": rounding.id})
        product = self._make_product("Rounded", 12.99, 20, True, "on_payment")
        move = self._close_session(
            [{"lines": [(product, 1)], "payments": [(self.cash_pm1, 13.0)]}]
        )
        receivable = move.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        )
        self.assertEqual(sum(receivable.mapped("balance")), 13.0, "rounded entry")
        self.assertEqual(sum(self._declared_payments(move).values()), 12.99)

    def test_payments_do_not_depend_on_the_amounts_odoo_computed(self):
        """Whatever the native ratio gives, the result is the same: no double fix."""
        move = self._close_session(
            [[(self.pay_20_incl, 1), (self.pay_20_excl, 1)], [(self.pay_20_incl, -1)]]
        )
        payments = self._payment_moves(move)
        builder = self.env["pdp.flow.10.xml.builder"]

        def amounts(summary):
            return sorted(
                round(subtotal["tax_amount"], 2)
                for subtotals, _move in summary.values()
                for subtotal in subtotals
            )

        expected = amounts(builder._get_payments_summary(move, payments))
        self.assertEqual(round(sum(expected), 2), 120.0)
        for odoo_value in (87.27, 120.0, 0.0, -5.0):
            summary = builder._get_payments_summary(move, payments)
            for subtotals, _move in summary.values():
                for subtotal in subtotals:
                    subtotal["tax_amount"] = odoo_value
            builder._l10n_fr_pdp_fixes_set_entry_payments(move, summary)
            self.assertEqual(amounts(summary), expected)

    def _pay_customer_account(self, move, customer, amount, date):
        """The customer pays what stayed on its account: a payment, reconciled."""
        payment = self.env["account.payment"].create(
            {
                "partner_id": customer.id,
                "amount": amount,
                "payment_type": "inbound",
                "partner_type": "customer",
                "date": date,
                "journal_id": self.company_data["default_journal_bank"].id,
            }
        )
        payment.action_post()
        lines = move.line_ids + payment.move_id.line_ids
        lines.filtered(
            lambda line: (
                line.account_id.account_type == "asset_receivable"
                and line.partner_id == customer
                and not line.reconciled
            )
        ).reconcile()
