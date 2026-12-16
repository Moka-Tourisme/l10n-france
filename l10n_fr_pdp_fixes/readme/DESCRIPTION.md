Fixes to the French e-invoicing and e-reporting of Odoo (`l10n_fr_pdp`),
found while checking the files against the official rules.

- **POS, tax-included prices**: the closing entry of a POS session is already
  untaxed, but Flow 10 took the VAT out of it a second time. A sale of
  45.00 incl. VAT 20% was declared 31.25 excl. VAT instead of 37.50. The VAT
  declared is now the VAT booked, to the cent.
- **POS refunds** are deducted from the declaration instead of added to it.
- **POS payment methods that identify the customer**, and sales on a customer
  account: the payment is no longer mistaken for a product line without VAT.
  A sale of 42.55 paid this way was declared 0.00.
- **POS payments** (VAT on payment): the amount of a payment of a POS session
  is the money really collected, by rate, with the refunds deducted. Odoo
  divided it by the sum of the debits of the closing entry, which a refund
  inflates: 120.00 collected after a refund of 45.00 was declared 87.27. Only
  the VAT-on-payment sales are reported, and a payment is spread over the rates
  of the session in proportion to their amounts (exact when the session is
  fully paid).
- **Payment of a credit note**: the money given back is deducted from the
  payments report instead of added.
- **Factur-X credit note**: the invoice it corrects is cited (BR-FR-CO-05).
- **VAT due date of services** (BT-8) in UBL and Factur-X: on the invoice date
  or when the payment is received, following the *Tax Exigibility* of the
  tax. Odoo writes nothing in UBL and always the invoice date in Factur-X.

Nothing to configure. The sign of a POS refund or of the payment of a credit
note is corrected only when Odoo has not already done it, so a credit note is
never deducted twice.
