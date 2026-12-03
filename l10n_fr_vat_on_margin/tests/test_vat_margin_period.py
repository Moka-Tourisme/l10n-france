# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools.misc import format_amount

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install", "post_install_l10n")
class TestVatMarginPeriod(AccountTestInvoicingCommon):
    @classmethod
    @AccountTestInvoicingCommon.setup_country("fr")
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data["company"]
        cls.position = cls.env["account.fiscal.position"].search(
            [("company_id", "=", cls.company.id), ("vat_on_margin", "=", True)]
        )
        cls.partner = cls.env["res.partner"].create({"name": "Famille Dupont"})
        cls.hotel = cls.env["res.partner"].create({"name": "Hôtel de la Plage"})

    def _ref(self, xmlid):
        return self.env.ref(f"account.{self.company.id}_{xmlid}")

    def _use_english(self):
        """Compare the carry message in English, whatever the database language."""
        self.env = self.env(context=dict(self.env.context, lang="en_US"))

    def _move(self, move_type, lines, date, partner=None):
        """lines: list of (label, price excluding VAT, tax xmlid, account xmlid)."""
        move = self.env["account.move"].create(
            {
                "move_type": move_type,
                "partner_id": (partner or self.partner).id,
                "invoice_date": date,
                "date": date,
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": label,
                            "quantity": 1,
                            "price_unit": price,
                            "account_id": self._ref(account).id,
                            "tax_ids": [Command.set(self._ref(tax).ids)],
                        }
                    )
                    for label, price, tax, account in lines
                ],
            }
        )
        move.action_post()
        return move

    def _trip(self, date, amount=1200.0, goodies=False, move_type="out_invoice"):
        """Package sold under the margin scheme (0% margin tax, 706500)."""
        lines = [
            ("Séjour à Nice", amount, "vat_margin_tax_sale_0", "vat_margin_706500")
        ]
        if goodies:
            lines.append(("Sac de voyage", 20.0, "tva_normale", "pcg_707_account"))
        return self._move(move_type, lines, date)

    def _providers(self, date):
        """Hotel 600, restaurant 220 and coach 180 VAT included, non-deductible."""
        return self._move(
            "in_invoice",
            [
                ("Hôtel", 500.0, "vat_margin_tax_purchase_20", "vat_margin_604500"),
                (
                    "Restaurant",
                    200.0,
                    "vat_margin_tax_purchase_10",
                    "vat_margin_604500",
                ),
                ("Autocar", 150.0, "vat_margin_tax_purchase_20", "vat_margin_604500"),
            ],
            date,
            partner=self.hotel,
        )

    def _pay(self, move, date, amount=None):
        vals = {"payment_date": date}
        if amount is not None:
            vals["amount"] = amount
        return (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create(vals)
            ._create_payments()
        )

    def _period(self, date_from, post=True):
        period = self.env["vat.margin.period"].create(
            {"company_id": self.company.id, "date_from": date_from}
        )
        period.action_compute()
        if post:
            period.action_post()
        return period

    def _assert_od(self, period, base, ht, tax):
        move = period.move_id
        self.assertEqual(move.state, "posted")
        self.assertEqual(move.date.isoformat(), period.date_to.isoformat())
        by_account = {line.account_id.code: line for line in move.line_ids}
        self.assertEqual(by_account["706500"].debit, base)
        self.assertEqual(by_account["706510"].credit, ht)
        self.assertEqual(by_account["445715"].credit, tax)
        self.assertEqual(
            sorted(by_account["706510"].tax_tag_ids.mapped("name")),
            ["+08_base", "+A1"],
        )
        self.assertEqual(by_account["445715"].tax_tag_ids.mapped("name"), ["+08_taxe"])
        self.assertEqual(
            by_account["445715"].tax_line_id, self.company.vat_margin_tax_id
        )

    # Test 1
    def test_package_paid_in_the_month(self):
        invoice = self._trip("2026-12-02")
        bill = self._providers("2026-12-03")
        self.assertEqual(bill.amount_total, 1000.0)
        self._pay(invoice, "2026-12-10")
        self._pay(bill, "2026-12-11")
        period = self._period("2026-12-01")
        self.assertEqual(period.amount_received, 1200.0)
        self.assertEqual(period.amount_paid, 1000.0)
        self.assertEqual(period.base_ttc, 200.0)
        self._assert_od(period, 200.0, 166.67, 33.33)

    def test_detail_total_reads_as_the_margin(self):
        """Receipts and expenses must not be added up: the only summed column
        of the detail lists is the signed one, and it totals the margin."""
        invoice = self._trip("2026-12-02")
        bill = self._providers("2026-12-03")
        self._pay(invoice, "2026-12-10")
        self._pay(bill, "2026-12-11")
        period = self._period("2026-12-01", post=False)
        self.assertEqual(sum(period.line_ids.mapped("amount_signed")), 200.0)
        for xmlid, path in (
            ("vat_margin_period_line_view_list", "//list"),
            ("vat_margin_period_view_form", "//field[@name='line_ids']/list"),
        ):
            view = self.env.ref(f"l10n_fr_vat_on_margin.{xmlid}")
            tree = etree.fromstring(view.arch.encode())
            summed = [field.get("name") for field in tree.xpath(f"{path}//field[@sum]")]
            self.assertEqual(summed, ["amount_signed"], xmlid)

    # Test 2
    def test_goods_on_the_same_invoice_are_left_out(self):
        invoice = self._trip("2026-12-02", goodies=True)
        self.assertEqual(invoice.amount_total, 1224.0)
        bill = self._providers("2026-12-03")
        self._pay(invoice, "2026-12-10")
        self._pay(bill, "2026-12-11")
        period = self._period("2026-12-01")
        self.assertEqual(period.amount_received, 1200.0)
        self._assert_od(period, 200.0, 166.67, 33.33)

    # Test 4
    def test_negative_margin_is_carried_over(self):
        bill = self._providers("2026-11-20")
        self._pay(bill, "2026-11-25")
        invoice = self._trip("2026-11-28")
        november = self._period("2026-11-01")
        self.assertEqual(november.base_ttc, -1000.0)
        self.assertEqual(november.carry_out, 1000.0)
        self.assertFalse(november.move_id)
        self._pay(invoice, "2026-12-05")
        december = self._period("2026-12-01")
        self.assertEqual(december.carry_in, 1000.0)
        self.assertEqual(december.amount_received, 1200.0)
        self._assert_od(december, 200.0, 166.67, 33.33)

    # Test 7
    def test_partial_payment_keeps_the_share_of_the_margin(self):
        invoice = self._trip("2026-12-02", goodies=True)
        self._pay(invoice, "2026-12-10", amount=612.0)
        period = self._period("2026-12-01", post=False)
        self.assertEqual(period.amount_received, 600.0)

    # Test 8
    def test_refund_paid_back_is_deducted(self):
        invoice = self._trip("2026-12-02")
        self._pay(invoice, "2026-12-05")
        refund = self._trip("2026-12-06", amount=200.0, move_type="out_refund")
        self._pay(refund, "2026-12-08")
        period = self._period("2026-12-01", post=False)
        self.assertEqual(period.amount_received, 1000.0)

    def test_refund_matched_with_its_invoice_is_not_a_payment(self):
        invoice = self._trip("2026-12-02")
        refund = self._trip("2026-12-06", amount=200.0, move_type="out_refund")
        (invoice + refund).line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        ).reconcile()
        self.assertEqual(invoice.amount_residual, 1000.0)
        period = self._period("2026-12-01", post=False)
        self.assertFalse(period.line_ids)

    # Test 9
    def test_late_reconciliation_is_caught_up_once(self):
        invoice = self._trip("2026-10-02")
        payment = self.env["account.payment"].create(
            {
                "payment_type": "inbound",
                "partner_type": "customer",
                "partner_id": self.partner.id,
                "amount": 1200.0,
                "date": "2026-10-15",
            }
        )
        payment.action_post()
        october = self._period("2026-10-01")
        self.assertFalse(october.line_ids)
        (invoice.line_ids + payment.move_id.line_ids).filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
        ).reconcile()
        november = self._period("2026-11-01")
        self.assertEqual(november.amount_received, 1200.0)
        self.assertEqual(november.line_ids.payment_date.isoformat(), "2026-10-15")
        december = self._period("2026-12-01")
        self.assertFalse(december.line_ids)
        self.assertEqual(december.amount_received, 0.0)

    # Test 10
    def test_periods_follow_each_other(self):
        november = self._period("2026-11-01", post=False)
        with self.assertRaises(ValidationError):
            self._period("2026-11-01", post=False)
        december = self.env["vat.margin.period"].create(
            {"company_id": self.company.id, "date_from": "2026-12-01"}
        )
        with self.assertRaises(UserError):
            december.action_post()
        november.action_post()
        december.action_compute()
        december.action_post()
        with self.assertRaises(ValidationError):
            november.action_cancel()

    # Test 11
    def test_cancel_reverses_and_compute_again(self):
        invoice = self._trip("2026-12-02")
        self._pay(invoice, "2026-12-10")
        period = self._period("2026-12-01")
        move = period.move_id
        self.assertEqual(period.tax_amount, 200.0)
        period.action_cancel()
        self.assertEqual(period.state, "draft")
        self.assertFalse(period.move_id)
        self.assertFalse(period.line_ids)
        self.assertTrue(move.reversal_move_ids)
        self.assertEqual(move.reversal_move_ids.state, "posted")
        period.action_compute()
        period.action_post()
        self.assertEqual(period.tax_amount, 200.0)
        self.assertNotEqual(period.move_id, move)

    # Test 12
    def test_rounding_of_the_vat(self):
        """100.05 x 20 / 120 = 16.675 gives 16.68, while 20% of the margin
        excluding VAT (83.37) gives 16.67: the entry keeps the first one."""
        invoice = self._trip("2026-12-02", amount=100.05)
        self._pay(invoice, "2026-12-10")
        period = self._period("2026-12-01")
        self._assert_od(period, 100.05, 83.37, 16.68)
        self.assertEqual(period.move_id.amount_total, 100.05)

    # Test 13
    def test_billing_user_cannot_post(self):
        invoice = self._trip("2026-12-02")
        self._pay(invoice, "2026-12-10")
        period = self._period("2026-12-01", post=False)
        for groups in ("account.group_account_invoice", "account.group_account_user"):
            user = new_test_user(
                self.env,
                login=f"user-{groups}",
                groups=groups,
                company_id=self.company.id,
            )
            with self.assertRaises(AccessError):
                period.with_user(user).action_post()
        self.assertEqual(period.state, "draft")

    # Test 15
    def test_month_is_refused_while_the_previous_one_is_draft(self):
        """A draft month does not retain its payments: the next month would
        count them again (and the VAT of a positive month be paid twice)."""
        invoice = self._trip("2026-11-28")
        self._pay(invoice, "2026-11-30")
        november = self._period("2026-11-01", post=False)
        self.assertEqual(november.amount_received, 1200.0)
        december = self.env["vat.margin.period"].create(
            {"company_id": self.company.id, "date_from": "2026-12-01"}
        )
        with self.assertRaises(UserError):
            december.action_compute()
        with self.assertRaises(UserError):
            december.action_post()
        november.action_post()
        december.action_compute()
        self.assertEqual(december.amount_received, 0.0)
        self.assertEqual(december.carry_in, 0.0)

    # Test 16
    def test_cancelled_month_does_not_block_the_next_one(self):
        november = self._period("2026-11-01", post=False)
        november.action_cancel()
        december = self._period("2026-12-01", post=False)
        self.assertEqual(december.state, "draft")

    # Test 17
    def test_negative_month_says_what_happens(self):
        self._use_english()
        bill = self._providers("2026-11-20")
        self._pay(bill, "2026-11-25")
        november = self._period("2026-11-01")
        self.assertFalse(november.move_id)
        self.assertIn("no journal entry", november.carry_message)
        self.assertIn(
            format_amount(self.env, 1000.0, self.company.currency_id),
            november.carry_message,
        )
        self.assertIn("next period", november.carry_message)
        self.assertIn("no journal entry", str(november.message_ids[0].body))

    # Test 18
    def test_excess_is_shown_at_the_end_of_the_fiscal_year(self):
        self._use_english()
        bill = self._providers("2026-12-20")
        self._pay(bill, "2026-12-22")
        december = self._period("2026-12-01")
        self.assertIn("End of the fiscal year", december.carry_message)
        # The excess goes on across the year end, without limit.
        january = self._period("2027-01-01", post=False)
        self.assertEqual(january.carry_in, 1000.0)

    # Test 19
    def test_statement_is_printable_for_each_period(self):
        invoice = self._trip("2026-12-02")
        self._pay(invoice, "2026-12-10")
        period = self._period("2026-12-01")
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "l10n_fr_vat_on_margin.report_vat_margin_period", period.ids
            )[0]
            .decode()
        )
        self.assertIn("TVAM/2026/12", html)
        self.assertIn("Famille Dupont", html)
        pdf = self.env["ir.actions.report"]._render_qweb_pdf(
            "l10n_fr_vat_on_margin.report_vat_margin_period", period.ids
        )[0]
        self.assertTrue(pdf)
