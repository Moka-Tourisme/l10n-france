# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from dateutil.relativedelta import relativedelta

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import date_utils, float_compare
from odoo.tools.misc import format_amount


class VatMarginPeriod(models.Model):
    _name = "vat.margin.period"
    _description = "VAT on Margin Period"
    _inherit = ["mail.thread"]
    _order = "date_from desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(
        string="Start Date",
        required=True,
        default=lambda self: self._default_date_from(),
        tracking=True,
    )
    date_to = fields.Date(
        string="End Date", compute="_compute_date_to", store=True, precompute=True
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("posted", "Posted"),
            ("cancel", "Cancelled"),
        ],
        default="draft",
        required=True,
        readonly=True,
        copy=False,
        tracking=True,
    )
    line_ids = fields.One2many(
        comodel_name="vat.margin.period.line",
        inverse_name="period_id",
        string="Detail",
        readonly=True,
        copy=False,
    )
    line_count = fields.Integer(compute="_compute_line_count")
    carry_in = fields.Monetary(
        string="Carry-over In",
        tracking=True,
        help="Negative margin brought forward from the previous period, "
        "deducted from this one. Read from the previous period; it can be "
        "typed only on the first period of the company (opening balance).",
    )
    has_previous = fields.Boolean(compute="_compute_has_previous")
    amount_received = fields.Monetary(
        string="Receipts",
        compute="_compute_amounts",
        store=True,
        help="Customer payments of the period, for their part under the margin "
        "scheme; refunds are deducted.",
    )
    amount_paid = fields.Monetary(
        string="Expenses",
        compute="_compute_amounts",
        store=True,
        help="Supplier payments of the period, for their part under the margin "
        "scheme; refunds are deducted.",
    )
    base_ttc = fields.Monetary(
        string="Margin (VAT incl.)",
        compute="_compute_amounts",
        store=True,
        tracking=True,
        help="Receipts minus expenses minus the carry-over in.",
    )
    tax_amount = fields.Monetary(
        string="VAT on Margin",
        compute="_compute_amounts",
        store=True,
        tracking=True,
    )
    base_ht = fields.Monetary(
        string="Margin (VAT excl.)", compute="_compute_amounts", store=True
    )
    carry_out = fields.Monetary(
        string="Carry-over Out",
        compute="_compute_amounts",
        store=True,
        help="Negative margin brought forward to the next period.",
    )
    move_id = fields.Many2one(
        comodel_name="account.move",
        string="Journal Entry",
        readonly=True,
        copy=False,
        check_company=True,
    )
    carry_message = fields.Char(
        compute="_compute_carry_message",
        help="Explains why no journal entry is created and what is carried over.",
    )

    @api.model
    def _default_date_from(self):
        last = self.search(
            [("company_id", "=", self.env.company.id), ("state", "!=", "cancel")],
            order="date_from desc",
            limit=1,
        )
        if last:
            return last.date_to + relativedelta(days=1)
        today = fields.Date.context_today(self)
        return date_utils.start_of(today, "month") - relativedelta(months=1)

    @api.depends("date_from")
    def _compute_name(self):
        for period in self:
            period.name = (
                period.date_from and period.date_from.strftime("TVAM/%Y/%m") or "/"
            )

    @api.depends("date_from")
    def _compute_date_to(self):
        for period in self:
            period.date_to = period.date_from and date_utils.end_of(
                period.date_from, "month"
            )

    @api.depends("line_ids")
    def _compute_line_count(self):
        for period in self:
            period.line_count = len(period.line_ids)

    @api.depends("company_id", "date_from")
    def _compute_has_previous(self):
        for period in self:
            period.has_previous = bool(period._get_previous_periods())

    @api.depends("line_ids.amount_margin", "line_ids.direction", "carry_in")
    def _compute_amounts(self):
        for period in self:
            currency = period.company_id.currency_id
            received = sum(
                period.line_ids.filtered(lambda line: line.direction == "in").mapped(
                    "amount_margin"
                )
            )
            paid = sum(
                period.line_ids.filtered(lambda line: line.direction == "out").mapped(
                    "amount_margin"
                )
            )
            base = currency.round(received - paid - period.carry_in)
            rate = period.company_id.vat_margin_tax_id.amount
            if currency.compare_amounts(base, 0.0) > 0:
                tax = currency.round(base * rate / (100.0 + rate))
                carry_out = 0.0
            else:
                tax = 0.0
                carry_out = -base
            period.update(
                {
                    "amount_received": received,
                    "amount_paid": paid,
                    "base_ttc": base,
                    "tax_amount": tax,
                    "base_ht": base - tax if tax else 0.0,
                    "carry_out": carry_out,
                }
            )

    def _is_fiscal_year_end(self):
        self.ensure_one()
        return (
            self.company_id.compute_fiscalyear_dates(self.date_from)["date_to"]
            == self.date_to
        )

    def _get_carry_message(self):
        """Information shown when the margin of the period is not positive:
        no VAT is due, no entry is written, the excess is carried over."""
        self.ensure_one()
        if not self.line_ids and not self.carry_in:
            return False
        currency = self.company_id.currency_id
        if currency.compare_amounts(self.carry_out, 0.0) <= 0:
            return False
        amount = format_amount(self.env, self.carry_out, currency)
        if self._is_fiscal_year_end():
            return _(
                "Negative margin: no VAT is due and no journal entry is created. "
                "End of the fiscal year: %(amount)s remain to be offset against "
                "the margin of the next periods.",
                amount=amount,
            )
        return _(
            "Negative margin: no VAT is due and no journal entry is created. "
            "%(amount)s are carried over to the next period.",
            amount=amount,
        )

    @api.depends("line_ids", "carry_in", "carry_out", "date_from")
    def _compute_carry_message(self):
        for period in self:
            period.carry_message = period.date_from and period._get_carry_message()

    def _get_report_groups(self):
        """Detail lines grouped by travel file, for the printed statement:
        list of (file name, lines, margin of the file)."""
        self.ensure_one()
        groups = self.line_ids.grouped("sale_order_name")
        return [
            (name or _("No travel file"), lines, sum(lines.mapped("amount_signed")))
            for name, lines in sorted(groups.items(), key=lambda g: g[0] or "")
        ]

    # ------------------------------------------------------------------
    # Constraints
    # ------------------------------------------------------------------

    @api.constrains("date_from")
    def _check_date_from(self):
        for period in self:
            if period.date_from.day != 1:
                raise ValidationError(
                    _("A VAT on margin period starts on the first day of a month.")
                )

    @api.constrains("date_from", "company_id", "state")
    def _check_unique_month(self):
        for period in self.filtered(lambda p: p.state != "cancel"):
            duplicate = self.search_count(
                [
                    ("id", "!=", period.id),
                    ("company_id", "=", period.company_id.id),
                    ("date_from", "=", period.date_from),
                    ("state", "!=", "cancel"),
                ]
            )
            if duplicate:
                raise ValidationError(
                    _(
                        "There is already a VAT on margin period for %(month)s.",
                        month=period.name,
                    )
                )

    @api.constrains("state", "date_from")
    def _check_sequence_of_periods(self):
        for period in self:
            if period.state == "posted" and period._get_previous_periods().filtered(
                lambda p: p.state == "draft"
            ):
                raise ValidationError(
                    _(
                        "%(period)s cannot be posted while an earlier period is "
                        "still in draft: post the months in order.",
                        period=period.name,
                    )
                )
            if period.state == "draft" and period._get_next_periods().filtered(
                lambda p: p.state == "posted"
            ):
                raise ValidationError(
                    _(
                        "%(period)s cannot go back to draft: a later period is "
                        "already posted. Cancel the later periods first.",
                        period=period.name,
                    )
                )

    def _get_previous_periods(self):
        self.ensure_one()
        if not self.date_from:
            return self.browse()
        return self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("date_from", "<", self.date_from),
                ("state", "!=", "cancel"),
                ("id", "!=", self._origin.id),
            ],
            order="date_from desc",
        )

    def _get_next_periods(self):
        self.ensure_one()
        return self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("date_from", ">", self.date_from),
                ("state", "!=", "cancel"),
            ],
            order="date_from",
        )

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _get_start_date(self):
        """First day the margin scheme is declared by this module: payments
        before it were declared elsewhere (previous software or method)."""
        self.ensure_one()
        first = self.search(
            [("company_id", "=", self.company_id.id), ("state", "!=", "cancel")],
            order="date_from",
            limit=1,
        )
        return min(first.date_from, self.date_from) if first else self.date_from

    def _get_margin_moves(self):
        """Posted invoices and refunds carrying at least one line under the
        margin scheme."""
        self.ensure_one()
        return self.env["account.move"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "=", "posted"),
                ("move_type", "!=", "entry"),
                ("invoice_line_ids.tax_ids.vat_on_margin", "=", True),
            ]
        )

    def _get_retained_pairs(self):
        """Document and payment items already declared by a posted period.

        Read by items rather than by reconciliation: a reconciliation undone
        then made again is a new record for the same payment.
        """
        self.ensure_one()
        lines = self.env["vat.margin.period.line"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("period_id.state", "=", "posted"),
                ("period_id", "!=", self.id),
            ]
        )
        return {(line.source_line_id.id, line.counterpart_line_id.id) for line in lines}

    @api.model
    def _get_margin_ratio(self, move):
        """Part of the document under the margin scheme: VAT-included amount
        of its margin lines over its total (deducted down payments included)."""
        if move.currency_id.is_zero(move.amount_total):
            return 0.0
        margin_total = sum(
            move.invoice_line_ids.filtered(
                lambda line: line.display_type == "product"
                and line.tax_ids.filtered("vat_on_margin")
            ).mapped("price_total")
        )
        return margin_total / move.amount_total

    @api.model
    def _get_sale_order_name(self, move):
        """Name of the sales order (the travel file) behind the document.

        The module depends neither on sale nor on purchase: the links are read
        only when the fields exist (sale for a customer invoice, sale_purchase
        for a vendor bill created from a purchase order).
        """
        lines = move.invoice_line_ids.filtered(
            lambda line: line.tax_ids.filtered("vat_on_margin")
        )
        orders = None
        if "sale_line_ids" in lines._fields:
            orders = lines.sale_line_ids.order_id
        if not orders and "purchase_line_id" in lines._fields:
            purchase_lines = lines.purchase_line_id
            if "sale_line_id" in purchase_lines._fields:
                orders = purchase_lines.sale_line_id.order_id
        return orders[:1].name if orders else False

    def _get_line_values(self):
        """Values of the detail lines: one per reconciliation of a margin
        document with a payment.

        Same reading as the cash basis taxes of Odoo
        (``account.partial.reconcile._collect_tax_cash_basis_values``): the
        reconciled amount over the total of the document gives the paid share,
        the date of the counterpart is the payment date, and a document
        reconciled with another invoice or refund is not a payment.
        """
        self.ensure_one()
        moves = self._get_margin_moves()
        if not moves:
            return []
        start = self._get_start_date()
        retained_pairs = self._get_retained_pairs()
        partials = self.env["account.partial.reconcile"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("max_date", ">=", start),
                "|",
                ("debit_move_id.move_id", "in", moves.ids),
                ("credit_move_id.move_id", "in", moves.ids),
            ]
        )
        move_ids = set(moves.ids)
        exchange_moves = partials.exchange_move_id
        values = []
        ratios = {}
        for partial in partials:
            for side, other in (("debit", "credit"), ("credit", "debit")):
                source_line = partial[f"{side}_move_id"]
                counterpart_line = partial[f"{other}_move_id"]
                move = source_line.move_id
                counterpart = counterpart_line.move_id
                if move.id not in move_ids:
                    continue
                if (
                    counterpart.is_invoice(include_receipts=True)
                    or counterpart in exchange_moves
                    or counterpart.tax_cash_basis_origin_move_id
                ):
                    continue
                if (source_line.id, counterpart_line.id) in retained_pairs:
                    continue
                payment_date = counterpart_line.date
                if not start <= payment_date <= self.date_to:
                    continue
                if move.id not in ratios:
                    ratios[move.id] = self._get_margin_ratio(move)
                values.append(
                    self._prepare_line_values(
                        partial, source_line, counterpart_line, ratios[move.id]
                    )
                )
        return values

    def _prepare_line_values(self, partial, source_line, counterpart_line, ratio):
        move = source_line.move_id
        sign = -1 if move.move_type in ("out_refund", "in_refund") else 1
        amount = sign * partial.amount
        return {
            "period_id": self.id,
            "partial_id": partial.id,
            "source_line_id": source_line.id,
            "counterpart_line_id": counterpart_line.id,
            "move_id": move.id,
            "payment_move_id": counterpart_line.move_id.id,
            "direction": (
                "in" if move.is_sale_document(include_receipts=True) else "out"
            ),
            "partner_id": move.commercial_partner_id.id,
            "sale_order_name": self._get_sale_order_name(move),
            "payment_date": counterpart_line.date,
            "amount": amount,
            "margin_ratio": ratio,
            "amount_margin": self.company_id.currency_id.round(amount * ratio),
        }

    def _compute_lines(self):
        for period in self:
            if period.state != "draft":
                raise UserError(_("Only a draft period can be computed."))
            previous = period._get_previous_periods()[:1]
            if previous.state == "draft":
                raise UserError(
                    _(
                        "%(previous)s is still in draft: post it before "
                        "computing %(period)s, otherwise its payments would be "
                        "counted twice.",
                        previous=previous.name,
                        period=period.name,
                    )
                )
            period.line_ids.unlink()
            vals = {"line_ids": [Command.create(v) for v in period._get_line_values()]}
            if previous:
                vals["carry_in"] = previous.carry_out
            period.write(vals)

    def action_compute(self):
        self._compute_lines()
        return True

    # ------------------------------------------------------------------
    # Journal entry
    # ------------------------------------------------------------------

    def _check_settings(self):
        self.ensure_one()
        company = self.company_id
        missing = [
            company._fields[fname].get_description(self.env)["string"]
            for fname in (
                "vat_margin_journal_id",
                "vat_margin_ttc_account_id",
                "vat_margin_ht_account_id",
                "vat_margin_tax_id",
            )
            if not company[fname]
        ]
        if missing:
            raise UserError(
                _(
                    "Set the following in Accounting > Configuration > Settings > "
                    "VAT on Margin: %(fields)s",
                    fields=", ".join(missing),
                )
            )
        repartition = company.vat_margin_tax_id.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "tax"
        )
        if len(repartition) != 1 or not repartition.account_id:
            raise UserError(
                _(
                    "The tax %(tax)s needs exactly one tax repartition line with "
                    "an account.",
                    tax=company.vat_margin_tax_id.display_name,
                )
            )
        return repartition

    def _prepare_move_values(self):
        """The three lines are written as they are, so that the VAT is exactly
        the margin times rate / (100 + rate), without the one cent gap a
        computation from the amount excluding VAT can give."""
        self.ensure_one()
        repartition = self._check_settings()
        company = self.company_id
        tax = company.vat_margin_tax_id
        base_repartition = tax.invoice_repartition_line_ids.filtered(
            lambda r: r.repartition_type == "base"
        )
        label = _("VAT on margin %(period)s", period=self.name)
        return {
            "move_type": "entry",
            "journal_id": company.vat_margin_journal_id.id,
            "date": self.date_to,
            "ref": label,
            "line_ids": [
                Command.create(
                    {
                        "name": label,
                        "account_id": company.vat_margin_ttc_account_id.id,
                        "debit": self.base_ttc,
                        "credit": 0.0,
                    }
                ),
                Command.create(
                    {
                        "name": label,
                        "account_id": company.vat_margin_ht_account_id.id,
                        "debit": 0.0,
                        "credit": self.base_ht,
                        "tax_ids": [Command.set(tax.ids)],
                        "tax_tag_ids": [Command.set(base_repartition.tag_ids.ids)],
                    }
                ),
                Command.create(
                    {
                        "name": tax.name,
                        "display_type": "tax",
                        "account_id": repartition.account_id.id,
                        "debit": 0.0,
                        "credit": self.tax_amount,
                        "tax_repartition_line_id": repartition.id,
                        "tax_tag_ids": [Command.set(repartition.tag_ids.ids)],
                        "tax_base_amount": self.base_ht,
                    }
                ),
            ],
        }

    def action_post(self):
        for period in self:
            if period.state != "draft":
                raise UserError(_("Only a draft period can be posted."))
            # Recompute: a reconciliation may have been made, or an earlier
            # period posted, since the last computation.
            period._compute_lines()
            # Written first: the order of the months is checked before any
            # entry is created.
            period.state = "posted"
            currency = period.company_id.currency_id
            if (
                float_compare(
                    period.base_ttc, 0.0, precision_rounding=currency.rounding
                )
                > 0
            ):
                move = self.env["account.move"].create(period._prepare_move_values())
                move.action_post()
                period.move_id = move
            elif period.carry_message:
                period.message_post(body=period.carry_message)
        return True

    def action_cancel(self):
        """Posted: the entry is reversed and the period goes back to draft, to
        be computed again. Draft: the period is cancelled."""
        for period in self:
            if period.state == "posted":
                if period.move_id:
                    reversal = period.move_id._reverse_moves(
                        [
                            {
                                "date": period.move_id.date,
                                "ref": _("Reversal of: %s", period.move_id.ref),
                            }
                        ],
                        cancel=True,
                    )
                    period.message_post(
                        body=_(
                            "Journal entry %(move)s reversed by %(reversal)s.",
                            move=period.move_id._get_html_link(),
                            reversal=reversal._get_html_link(),
                        )
                    )
                period.line_ids.unlink()
                period.write({"state": "draft", "move_id": False})
            elif period.state == "draft":
                period.line_ids.unlink()
                period.state = "cancel"
        return True

    def action_draft(self):
        self.filtered(lambda p: p.state == "cancel").state = "draft"
        return True

    @api.ondelete(at_uninstall=False)
    def _unlink_except_posted(self):
        if self.filtered(lambda p: p.state == "posted"):
            raise UserError(_("A posted period cannot be deleted: cancel it first."))

    # ------------------------------------------------------------------
    # Smart buttons
    # ------------------------------------------------------------------

    def action_open_move(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": self.move_id.id,
            "view_mode": "form",
        }

    def action_open_lines(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "l10n_fr_vat_on_margin.vat_margin_period_line_action"
        )
        action["domain"] = [("period_id", "=", self.id)]
        action["context"] = {"search_default_group_by_sale_order": 1}
        return action


class VatMarginPeriodLine(models.Model):
    _name = "vat.margin.period.line"
    _description = "VAT on Margin Period Detail"
    _order = "payment_date, id"

    period_id = fields.Many2one(
        comodel_name="vat.margin.period",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="period_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    partial_id = fields.Many2one(
        comodel_name="account.partial.reconcile",
        string="Reconciliation",
        ondelete="set null",
        index="btree_not_null",
    )
    source_line_id = fields.Many2one(
        comodel_name="account.move.line", string="Document Item", ondelete="set null"
    )
    counterpart_line_id = fields.Many2one(
        comodel_name="account.move.line", string="Payment Item", ondelete="set null"
    )
    move_id = fields.Many2one(
        comodel_name="account.move", string="Document", ondelete="set null"
    )
    payment_move_id = fields.Many2one(
        comodel_name="account.move", string="Payment", ondelete="set null"
    )
    direction = fields.Selection(
        selection=[("in", "Receipt"), ("out", "Expense")], required=True
    )
    partner_id = fields.Many2one(comodel_name="res.partner", string="Partner")
    sale_order_name = fields.Char(
        string="Sales Order",
        help="Travel file the document belongs to: the sales order of the "
        "invoice, or the one the purchase order was created from.",
    )
    payment_date = fields.Date()
    amount = fields.Monetary(
        string="Reconciled Amount",
        help="Amount of the reconciliation; negative for a refund.",
    )
    margin_ratio = fields.Float(
        string="Margin Share",
        digits=(16, 4),
        help="Part of the document under the margin scheme.",
    )
    amount_margin = fields.Monetary(
        string="Retained Amount",
        help="Reconciled amount times the margin share.",
    )
    amount_signed = fields.Monetary(
        string="Margin Contribution",
        compute="_compute_amount_signed",
        store=True,
        help="Retained amount, negative for an expense: the total is the margin.",
    )

    @api.depends("amount_margin", "direction")
    def _compute_amount_signed(self):
        for line in self:
            sign = 1 if line.direction == "in" else -1
            line.amount_signed = sign * line.amount_margin
