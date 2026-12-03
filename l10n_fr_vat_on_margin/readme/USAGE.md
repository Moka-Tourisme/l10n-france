1. Create a quotation for the package and set the fiscal position
   *Package, margin scheme*.
2. Invoice it: the lines carry the 0% margin tax, the revenue goes to 706500,
   the totals show no VAT and the legal mention is printed under them.
3. For the provider bills of the same file, set the same fiscal position:
   the VAT of the provider is not deductible and goes to account 604500.

**Monthly declaration**

4. Open *Accounting > Accounting > Declarations > VAT on Margin* and create
   the period: it proposes the month after the last one.
5. Click *Compute*. The period lists every payment of a document under the
   margin scheme (customer invoice or refund, vendor bill or refund) whose
   payment date is in the month or before, and that no posted period has
   declared yet: a payment of October reconciled in December is declared in
   December, once. A document reconciled with another invoice or refund
   (credit note matched with its invoice) is not a payment and is left out.
   A payment registered on a bank journal without outstanding account has no
   journal entry yet: it counts when the bank statement line is reconciled,
   at the date of the statement line.
   Each payment is retained for the part of the document under the margin
   scheme: on an invoice of 1,224 with 1,200 of package and 24 of goods, a
   payment of 612 retains 600.
6. The margin is receipts minus expenses minus the carry-over of the previous
   period. When it is positive, *Post* writes on the last day of the month
   the entry: debit 706500 (margin VAT included), credit 706510 (margin VAT
   excluded, tagged box 08 base) and credit 445715 (VAT, tagged box 08 tax).
   When it is zero or negative, no entry is written: a message on the period
   says so, and the amount is carried over to the next period, without time
   limit and from one fiscal year to the next. On the last period of a fiscal
   year the message gives the excess still to be offset. A period cannot be
   computed while the previous one is still in draft.
7. *Cancel* on a posted period reverses its entry and puts it back in draft.
   Months are posted in order, and a month cannot be cancelled once the next
   one is posted.

*Print* on a period gives the statement of the declaration (receipts,
expenses, carry-overs in and out, detail by file), to be kept as a supporting
document.

The *Payments* button opens the detail, grouped by sales order (travel file),
with a pivot view and the standard export. The sales order is read on the
invoice lines when *Sales* is installed, and through the purchase order for a
vendor bill when *Purchase and Sales* (``sale_purchase``) is installed;
without them the column stays empty.

Accounting managers create, compute, post and cancel the periods; accountants
can read them.
