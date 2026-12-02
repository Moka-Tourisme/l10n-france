.. image:: https://odoo-community.org/readme-banner-image
   :target: https://odoo-community.org/get-involved?utm_source=readme
   :alt: Odoo Community Association

========================================
France - VAT on Margin (Travel Agencies)
========================================

.. |badge1| image:: https://img.shields.io/badge/license-AGPL--3-blue.png
    :target: http://www.gnu.org/licenses/agpl-3.0-standalone.html
    :alt: License: AGPL-3

|badge1|

Fiscal base of the margin scheme (*TVA sur marge*, art. 266-1-e and
242 nonies A of the CGI) for French travel agencies.

The invoice shows the price of the package without VAT and the legal
mention; the VAT is declared once a month on the margin, not on each
invoice. This module provides what the invoice needs:

- a flag ``VAT on Margin`` on taxes, fiscal positions, products and product
  categories;
- the accounts, the 0% sale tax, the non-deductible purchase taxes, the
  tax of the monthly entry and the fiscal position *Forfait, régime de la
  marge*, loaded with the French chart (and added to the companies that
  already use it when the module is installed);
- the legal mention printed on the invoice and sent as exemption reason in
  the electronic invoice (UBL / Factur-X: category ``E``, code ``VATEX-EU-D``).

Computing the monthly VAT and posting its entry is not part of this module.

**Table of contents**

.. contents::
   :local:

Configuration
=============

The French chart creates, for each French company, the following data. They
can all be renamed; accounts are created only if no account of the company
has the same code.

**Accounts**

- ``706500`` Travel sales under the margin scheme (VAT incl.): income, the
  VAT-included amount, debited by the monthly entry.
- ``706510`` Margin under the margin scheme (VAT excl.): income, the margin
  excluding VAT.
- ``604500`` Travel purchases under the margin scheme (VAT incl.): expense,
  includes the non-deductible VAT.
- ``445715`` VAT collected on margin.

**Taxes**

- *0% Margin scheme (travel)*: sale tax, 0%, flagged ``VAT on Margin``,
  electronic category ``E`` with reason code ``VATEX-EU-D``, and the legal
  mention *Régime particulier - Agences de voyages (art. 266-1-e et 242
  nonies A, annexe II CGI)* in its *Legal Notes* field. That text is printed
  on the invoice and sent as exemption reason in the electronic invoice. Edit
  it in *Accounting > Configuration > Taxes*.
- *5.5%, 10% and 20% Non-deductible (margin scheme)*: purchase taxes whose VAT
  is not deductible; its amount goes to the account of the line (604500 under
  the fiscal position).
- *0% Margin scheme (supplier without VAT)*: purchase tax for providers who do
  not charge VAT.
- *20% VAT on margin (journal entry)*: used by the monthly entry only, never on
  a product. It carries the VAT return tags of box 08.

**Fiscal position** *Package, margin scheme*: replaces the 20%, 10% and 5.5%
service sale taxes by the 0% margin tax, the service purchase taxes by the
non-deductible ones, and the accounts 706000 and 604000 by 706500 and 604500.
Goods taxes and account 707000 are not mapped: goods sold on the same invoice
keep their normal VAT.

**Settings**: *Accounting > Configuration > Settings > VAT on Margin* holds the
journal of the monthly entry, the two income accounts and the tax. They are
filled with the data above and never overwritten once chosen.

Usage
=====

1. Create a quotation for the package and set the fiscal position *Package,
   margin scheme*.
2. Invoice it: the lines carry the 0% margin tax, the revenue goes to 706500,
   the totals show no VAT and the legal mention is printed under them.
3. For the provider bills of the same file, set the same fiscal position: the
   VAT of the provider is not deductible and goes to account 604500.

Bug Tracker
===========

Bugs are tracked on `GitHub Issues <https://github.com/Moka-Tourisme/l10n-france/issues>`_.

Credits
=======

Authors
-------

* Moka Tourisme

Contributors
------------

- Moka Tourisme (https://www.mokatourisme.fr)
