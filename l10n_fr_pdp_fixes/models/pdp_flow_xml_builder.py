# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, models


class PdpFlow10XMLBuilder(models.AbstractModel):
    _inherit = "pdp.flow.10.xml.builder"

    # -------------------------------------------------------------------------
    # POS closing entries
    # -------------------------------------------------------------------------

    @api.model
    def _get_tax_summary(self, move_lines, *args, **kwargs):
        """Report POS closing entries with the VAT that was booked.

        The income lines of a POS session entry are already untaxed, and the
        refunds are booked as debits. The native summary treats them as
        invoice lines: it extracts the VAT a second time from a tax-included
        price, and it adds the refunds instead of deducting them.

        The receivable lines of the entry are payments, not sales: they are
        left out. Odoo books the payments of an identified customer (and the
        sales on a customer account) with the display type of a product line.
        """
        move_lines = move_lines.filtered(
            lambda line: not self._l10n_fr_pdp_fixes_is_entry_receivable(line)
        )
        entry_lines = move_lines.filtered(self._l10n_fr_pdp_fixes_is_entry_line)
        if not entry_lines:
            return super()._get_tax_summary(move_lines, *args, **kwargs)
        aggregation = kwargs.get("agregation_function") or (
            args[3] if len(args) > 3 else False
        )
        result = super()._get_tax_summary(move_lines - entry_lines, *args, **kwargs)
        for move, lines in entry_lines.grouped("move_id").items():
            parts = []  # [(key, summary, sign)], one per line
            for line in lines:
                # `force_price_include` is the native switch of `compute_all`:
                # the amount of the line is the base, whatever the tax setting.
                summary = super()._get_tax_summary(
                    line.with_context(force_price_include=False), *args, **kwargs
                )
                key = None
                if aggregation:
                    if not summary:
                        continue
                    key, summary = next(iter(summary.items()))
                sign = self._l10n_fr_pdp_fixes_get_missing_sign(line, summary)
                parts.append((key, summary, sign))
            self._l10n_fr_pdp_fixes_align_on_booked_vat(move, parts)
            for key, summary, sign in parts:
                target = result[key] if aggregation else result
                self._l10n_fr_pdp_fixes_add_summary(target, summary, sign)
        return result

    @api.model
    def _l10n_fr_pdp_fixes_is_entry_line(self, line):
        return line.display_type == "product" and line.move_id.move_type == "entry"

    @api.model
    def _l10n_fr_pdp_fixes_is_entry_receivable(self, line):
        return (
            line.move_id.move_type == "entry"
            and line.account_id.account_type == "asset_receivable"
        )

    @api.model
    def _l10n_fr_pdp_fixes_get_missing_sign(self, line, summary):
        """-1 when the native summary reports a refund line as a positive amount.

        A line debited on an income account is a refund. If Odoo has already
        signed it, nothing is left to do: a credit note is never deducted twice.
        """
        if line.amount_currency <= 0:
            return 1
        reported = summary["taxable_amount_total"] or summary["tax_total"]
        return 1 if reported < 0 else -1

    @api.model
    def _l10n_fr_pdp_fixes_align_on_booked_vat(self, move, parts):
        """The VAT declared is the VAT booked, to the cent.

        Computing the VAT line by line can differ by a few cents from the
        entry, which books it per tax. The difference goes on the last line
        carrying the tax.
        """
        booked = defaultdict(float)
        for tax_line in move.line_ids.filtered("tax_line_id"):
            if tax_line.tax_repartition_line_id.factor_percent > 0:
                booked[tax_line.tax_line_id.id] -= tax_line.amount_currency
        declared = defaultdict(float)
        last = {}  # tax id -> (summary, subtotal, sign) of its last line
        for _key, summary, sign in parts:
            for tax, subtotal in summary["subtotals"].items():
                if tax and not isinstance(tax, str):
                    declared[tax.id] += sign * subtotal["tax_amount"]
                    last[tax.id] = (summary, subtotal, sign)
        for tax_id, (summary, subtotal, sign) in last.items():
            gap = move.currency_id.round(booked[tax_id] - declared[tax_id])
            if gap:
                summary["tax_total"] += sign * gap
                subtotal["tax_amount"] += sign * gap
                if "invoiced_tax_amount" in subtotal:
                    subtotal["invoiced_tax_amount"] += sign * gap

    @api.model
    def _l10n_fr_pdp_fixes_add_summary(self, target, source, sign):
        """Add `source` to `target`, both being tax summaries."""
        for key, value in source.items():
            if isinstance(value, dict):
                if isinstance(target, defaultdict) or key in target:
                    child = target[key]
                else:
                    child = target.setdefault(key, {})
                self._l10n_fr_pdp_fixes_add_summary(child, value, sign)
            elif isinstance(value, int | float):
                target[key] = target.get(key, 0) + sign * value
            elif target.get(key) is None:
                target[key] = value

    # -------------------------------------------------------------------------
    # Payments
    # -------------------------------------------------------------------------

    @api.model
    def _get_payments_summary(self, transaction, payments):
        """Amounts collected: credit note payments deducted, POS ones in real money.

        Ordinary invoices and credit notes keep the native computation, but a
        payment on a credit note is money given back: it is deducted.
        """
        summary = super()._get_payments_summary(transaction, payments)
        if transaction.move_type in ("out_refund", "in_refund"):
            for subtotals, _transaction in summary.values():
                # Only when Odoo has not already signed them.
                if sum(subtotal["tax_amount"] for subtotal in subtotals) > 0:
                    for subtotal in subtotals:
                        subtotal["tax_amount"] = -subtotal["tax_amount"]
        elif transaction.move_type == "entry":
            self._l10n_fr_pdp_fixes_set_entry_payments(transaction, summary)
        return summary

    @api.model
    def _l10n_fr_pdp_fixes_set_entry_payments(self, transaction, summary):
        """Replace the amounts of the payments of a POS closing entry.

        Natively the part of the VAT-on-payment sales collected by a payment is
        `payment / transaction.amount_total`. For an entry `amount_total` is the
        sum of the debits, so a refund (booked as a debit on an income account)
        inflates it, and the amounts no longer add up to the money collected.
        Here the denominator is what the customers owe: the balance of the
        receivable lines of the entry, which is the sales minus the refunds, the
        rounding and the tips. Amounts are computed from scratch, never scaled
        from the native ones, so a native fix of the ratio is not applied twice.

        The tax breakdown comes from the VAT-on-payment lines only: a debit-basis
        sale in the same session is not reported, whatever was paid. A payment is
        not tied to one order, so it is spread over the rates of the session in
        proportion to their amounts (exact when the session is fully paid).
        """
        tax_summary = self._get_tax_summary(
            transaction.line_ids,
            line_validation_function=(
                None
                if transaction._is_downpayment()
                else lambda line: any(
                    tax.tax_exigibility == "on_payment" for tax in line.tax_ids
                )
            ),
        )
        subtotals = list(tax_summary["subtotals"].values())
        receivable = transaction.line_ids.filtered(
            lambda line: (
                line.account_id.account_type
                in ("asset_receivable", "liability_payable")
            )
        )
        due = sum(receivable.mapped("balance"))
        reconciled = transaction._get_reconciled_amls()
        # Money given back (a refund paid in cash) has the opposite sign.
        by_payment = reconciled.grouped("move_id")
        paid = {
            payment: -sum(
                by_payment.get(payment, reconciled.browse()).mapped("balance")
            )
            for payment in summary
        }
        moved = sum(abs(aml.balance) for aml in reconciled)
        for payment, (payment_subtotals, _transaction) in summary.items():
            if len(payment_subtotals) != len(subtotals):
                continue  # not the breakdown known here: leave Odoo's
            if not transaction.currency_id.is_zero(due):
                ratio = paid[payment] / due
            else:
                # Sales and refunds cancel out: the money moved is shared by weight.
                ratio = abs(paid[payment]) / moved if moved else 0.0
            for payment_subtotal, subtotal in zip(
                payment_subtotals, subtotals, strict=True
            ):
                gross = (
                    subtotal.get("invoiced_tax_amount", subtotal["tax_amount"])
                    + subtotal["taxable_amount"]
                )
                payment_subtotal["tax_amount"] = gross * ratio
