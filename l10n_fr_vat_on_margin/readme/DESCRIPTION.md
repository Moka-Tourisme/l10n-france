Fiscal base of the margin scheme (*TVA sur marge*, art. 266-1-e and
242 nonies A of the CGI) for French travel agencies.

The invoice shows the price of the package without VAT and the legal
mention; the VAT is declared once a month on the margin, not on each
invoice. This module provides what the invoice needs:

- a flag `VAT on Margin` on taxes, fiscal positions, products and product
  categories;
- the accounts, the 0% sale tax, the non-deductible purchase taxes, the
  tax of the monthly entry and the fiscal position *Forfait, régime de la
  marge*, loaded with the French chart (and added to the companies that
  already use it when the module is installed);
- the legal mention printed on the invoice and sent as exemption reason in
  the electronic invoice (UBL / Factur-X: category `E`, code `VATEX-EU-D`).

Computing the monthly VAT and posting its entry is not part of this module.
