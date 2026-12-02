The French chart creates, for each French company, the following data (they
can all be renamed; accounts are created only if no account has the same
code).

**Accounts**

| Code   | Name                                          | Use                                   |
|--------|-----------------------------------------------|---------------------------------------|
| 706500 | Travel sales under the margin scheme (VAT incl.) | Income, VAT-included amount (debited by the monthly entry) |
| 706510 | Margin under the margin scheme (VAT excl.)       | Income, margin excluding VAT          |
| 604500 | Travel purchases under the margin scheme (VAT incl.) | Expense, includes the non-deductible VAT |
| 445715 | VAT collected on margin                          | VAT due on the margin                 |

**Taxes**

- *0% Margin scheme (travel)*: sale tax, 0%, flagged `VAT on Margin`,
  electronic category `E` with reason code `VATEX-EU-D`, legal mention
  *Régime particulier - Agences de voyages (art. 266-1-e et 242 nonies A,
  annexe II CGI)* in the *Legal Notes* field. The text of that field is
  printed on the invoice and sent as exemption reason in the electronic
  invoice. Edit it in *Accounting > Configuration > Taxes*.
- *5.5%, 10% and 20% Non-deductible (margin scheme)*: purchase taxes whose
  VAT is not deductible; its amount goes to the account of the line
  (604500 under the fiscal position).
- *0% Margin scheme (supplier without VAT)*: purchase tax for providers
  who do not charge VAT.
- *20% VAT on margin (journal entry)*: used by the monthly entry only, never
  on a product. It carries the VAT return tags of box 08.

**Fiscal position** *Package, margin scheme*: replaces the 20%, 10% and 5.5%
service sale taxes by the 0% margin tax, the service purchase taxes by the
non-deductible ones, and the accounts 706000 and 604000 by 706500 and 604500.
Goods taxes and account 707000 are not mapped: goods sold on the same invoice
keep their normal VAT. Set the position on the quotation or the invoice of the
package.

**Settings**: *Accounting > Configuration > Settings > VAT on Margin* holds the
journal of the monthly entry, the two income accounts and the tax. They are
filled with the data above, and never overwritten once chosen.

**Products**: on the *Accounting* tab of a product (or on its category, which
its products inherit), tick *VAT on Margin* for a travel service. On a
document that carries the margin scheme fiscal position, such a product is
booked on 706500 when sold and 604500 when bought, whatever the accounts of
its category are (a default category is on the goods accounts 707000 and
607000). Products that are not ticked, goodies for instance, keep their
accounts and their normal VAT.
