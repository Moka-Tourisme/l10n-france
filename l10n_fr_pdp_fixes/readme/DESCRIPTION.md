Fixes to the French e-invoicing and e-reporting of Odoo (`l10n_fr_pdp`),
found while checking the files against the official rules.

- **POS, tax-included prices**: the closing entry of a POS session is already
  untaxed, but Flow 10 took the VAT out of it a second time. A sale of
  45.00 incl. VAT 20% was declared 31.25 excl. VAT instead of 37.50. The VAT
  declared is now the VAT booked, to the cent.
- **POS refunds** are deducted from the declaration instead of added to it.
- **Payment of a credit note**: the money given back is deducted from the
  payments report instead of added.
- **Factur-X credit note**: the invoice it corrects is cited (BR-FR-CO-05).
- **VAT due date of services** (BT-8) in UBL and Factur-X: on the invoice date
  or when the payment is received, following the *Tax Exigibility* of the
  tax. Odoo writes nothing in UBL and always the invoice date in Factur-X.

Nothing to configure. The sign of a POS refund or of the payment of a credit
note is corrected only when Odoo has not already done it, so a credit note is
never deducted twice.
