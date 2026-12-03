Bridge between the monthly VAT on margin declaration
(`l10n_fr_vat_on_margin`) and the monthly or quarterly VAT return of
`l10n_fr_account_vat_return`. It is installed automatically when both are.

The VAT on the margin already reaches the CA3 through the journal entry of the
margin declaration (line 08, box A1). What the CA3 also asks for is the part
of the receipts that is **not taxed** because the margin scheme only taxes the
margin: box E2 ("Autres opérations non imposables"). This module computes it
from the declaration of each month.
