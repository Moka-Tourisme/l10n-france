# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from dateutil.relativedelta import relativedelta

from odoo import _, models


class L10nFrAccountVatReturn(models.Model):
    _inherit = "l10n.fr.account.vat.return"

    def _generate_operation_untaxed(self, speedy):
        super()._generate_operation_untaxed(speedy)
        self._generate_vat_margin_untaxed(speedy)

    def _get_vat_margin_periods(self):
        """Periods of the company that fall in this return (a quarter has three)."""
        self.ensure_one()
        return self.env["vat.margin.period"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("date_from", ">=", self.start_date),
                ("date_from", "<=", self.end_date),
                ("state", "!=", "cancel"),
            ]
        )

    def _get_vat_margin_untaxed_amount(self, period):
        """Part of the receipts of the month that is not taxed: the margin
        scheme taxes the margin only, the rest goes to box E2."""
        currency = period.company_id.currency_id
        return currency.round(period.amount_received - max(period.base_ttc, 0.0))

    def _generate_vat_margin_untaxed(self, speedy):
        self.ensure_one()
        periods = self._get_vat_margin_periods()
        posted = periods.filtered(lambda p: p.state == "posted")
        self._check_vat_margin_periods(periods)
        logs = []
        for period in posted:
            amount = self._get_vat_margin_untaxed_amount(period)
            if not speedy["currency"].is_zero(amount):
                logs.append(
                    {
                        "amount": amount,
                        "compute_type": "manual",
                        "note": period.name,
                    }
                )
        if not logs:
            return
        box = speedy["meaning_id2box"]["untaxed_op_france_exo"]
        if self.line_ids.filtered(lambda x: x.box_id == box):
            self._update_line(speedy, logs, box)
        else:
            self._create_line(speedy, logs, box)

    def _check_vat_margin_periods(self, periods):
        """Say in the chatter what the margin declaration lacks: a month that
        is still a draft, or that has no period at all, is not in box E2."""
        self.ensure_one()
        draft = periods.filtered(lambda p: p.state == "draft")
        if draft:
            self.message_post(
                body=_(
                    "Box E2: the VAT on margin declaration of %(periods)s is "
                    "still in draft, so it is not included. Post it, then go "
                    "back to manual and generate this return again.",
                    periods=", ".join(draft.mapped("name")),
                )
            )
        months = set(periods.mapped("date_from"))
        missing = []
        month = self.start_date
        while month <= self.end_date:
            if month not in months:
                missing.append(month.strftime("%Y-%m"))
            month += relativedelta(months=1)
        has_any = self.env["vat.margin.period"].search_count(
            [("company_id", "=", self.company_id.id), ("state", "!=", "cancel")]
        )
        if missing and has_any:
            self.message_post(
                body=_(
                    "Box E2: there is no VAT on margin declaration for "
                    "%(months)s. If the company sold travel under the margin "
                    "scheme that month, create and post it, then go back to "
                    "manual and generate this return again.",
                    months=", ".join(missing),
                )
            )
