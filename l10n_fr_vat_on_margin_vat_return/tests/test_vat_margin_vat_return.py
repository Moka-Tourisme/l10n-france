# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from dateutil.relativedelta import relativedelta

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged("post_install", "-at_install")
class TestVatMarginVatReturn(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env["res.company"]._test_fr_vat_create_company(
            company_name="FR Company VAT on margin"
        )
        cls.start_date = fields.Date.today() + relativedelta(months=-1, day=1)
        # Ordinary sales, 1400 of them in box E2 (other non-taxed operations)
        cls.company._test_create_invoice_data(cls.start_date)
        cls.other_e2 = 1400
        cls.vat_return_model = cls.env["l10n.fr.account.vat.return"]
        cls.box_e2 = cls.env.ref("l10n_fr_account_vat_return.ca3_db")

    def _period(self, date_from, received, paid, state="posted"):
        """Period with its detail typed in: only the amounts matter here."""
        period = self.env["vat.margin.period"].create(
            {"company_id": self.company.id, "date_from": date_from}
        )
        period.write(
            {
                "line_ids": [
                    Command.create({"direction": "in", "amount_margin": received}),
                    Command.create({"direction": "out", "amount_margin": paid}),
                ]
            }
        )
        if state != "draft":
            period.state = state
        return period

    def _generate(self, start_date=None, periodicity="1"):
        vat_return = self.vat_return_model.create(
            {
                "company_id": self.company.id,
                "start_date": start_date or self.start_date,
                "vat_periodicity": periodicity,
            }
        )
        vat_return.manual2auto()
        return vat_return

    def _e2(self, vat_return):
        line = vat_return.line_ids.filtered(lambda x: x.box_id == self.box_e2)
        self.assertEqual(len(line), 1)
        return line

    def test_e2_is_receipts_minus_margin(self):
        # Receipts 1900, expenses 1600: margin 300, so 1600 are not taxed
        period = self._period(self.start_date, 1900, 1600)
        self.assertEqual(period.base_ttc, 300)
        vat_return = self._generate()
        line = self._e2(vat_return)
        self.assertEqual(line.value, self.other_e2 + 1600)
        self.assertIn(period.name, line.log_ids.mapped("note"))

    def test_negative_margin_leaves_all_receipts_in_e2(self):
        self._period(self.start_date, 1000, 1500)
        self.assertEqual(self._e2(self._generate()).value, self.other_e2 + 1000)

    def test_draft_period_is_ignored_and_reported(self):
        period = self._period(self.start_date, 1900, 1600, state="draft")
        vat_return = self._generate()
        self.assertEqual(self._e2(vat_return).value, self.other_e2)
        messages = " ".join(vat_return.message_ids.mapped("body"))
        self.assertIn(period.name, messages)
        self.assertIn("still in draft", messages)

    def test_missing_period_is_reported(self):
        self._period(self.start_date + relativedelta(months=-1), 100, 50)
        vat_return = self._generate()
        self.assertEqual(self._e2(vat_return).value, self.other_e2)
        self.assertIn(
            self.start_date.strftime("%Y-%m"),
            " ".join(vat_return.message_ids.mapped("body")),
        )

    def test_company_without_period_has_no_message(self):
        vat_return = self._generate()
        self.assertEqual(self._e2(vat_return).value, self.other_e2)
        self.assertNotIn("margin", " ".join(vat_return.message_ids.mapped("body")))
