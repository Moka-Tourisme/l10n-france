# Parcours de validation : TVA sur marge, déclaration mensuelle (tâche #12302)

**Base** : une base française avec le plan comptable `fr` et `l10n_fr_vat_on_margin` mis
à jour en 18.0.2.1.0 (`-u`), `sale_purchase` installé pour voir le dossier (devis) des
factures fournisseurs. **Surfaces** : période de TVA sur marge (liste, formulaire,
détail en liste et pivot), écriture de TVA (OD), rapport de TVA (ligne 08) quand
`l10n_fr_reports` est installé. Hors périmètre : devis et commandes fournisseurs (lots 1
et 2, inchangés), caisse (PDV) et billetterie (les trois types de programme ne sont pas
touchés : le régime vise les dossiers vendus par devis). **Dimensions** : champs `Date`
sans heure, donc sans fuseau ; dates lues au format de la langue (fr_FR).

Un « dossier » est un devis de voyage à forfait ; la « marge » est ce qu'encaisse
l'agence moins ce qu'elle paie aux prestataires (hôtel, restaurant, autocar).

1. Préparer un dossier dans le mois proposé par la période suivante : facture client de
   1 200 € avec la position « Forfait, régime de la marge » (taxe 0 % marge, compte
   706500), payée dans le mois. `parcours.py` le fait seul.
2. Comptabilité > Comptabilité > Déclarations > TVA sur marge : la liste des périodes
   s'ouvre (`periodes-liste.png`).
3. Nouveau : le mois proposé suit la dernière période. Cliquer « Calculer ». Attendu :
   encaissements 1 200 €, base TTC 1 200 € moins le report entrant, TVA = base × 20/120,
   détail d'une ligne par paiement avec son dossier, sa part au régime et le montant
   retenu (`periode-calculee.png`).
4. Bouton « Paiements » : détail groupé par dossier, vue pivot disponible, export natif
   (`detail-pivot.png`).
5. « Comptabiliser » : la période passe à « Comptabilisée » ; bouton « Écriture
   comptable » : OD datée du dernier jour du mois, débit 706500 de la base, crédit
   706510 du HT (étiquettes `+A1`, `+08_base`), crédit 445715 de la TVA (étiquette
   `+08_taxe`) (`od-tva-marge.png`).
6. Rapport de TVA du mois (si `l10n_fr_reports`) : la ligne 08 porte la base HT et la
   TVA de l'OD (`rapport-tva-ligne-08.png`).
7. « Annuler » sur la période comptabilisée : l'OD est extournée, la période revient en
   brouillon ; « Calculer » puis « Comptabiliser » redonnent le même montant.

Rejouable par `docs/pr/vat-margin-period/parcours.py <dossier de sortie>` (variables
`PARCOURS_URL`, `PARCOURS_DB`, `PARCOURS_LOGIN`, `PARCOURS_PASSWORD`). Le script crée la
facture et le paiement de l'étape 1, puis la période du mois proposé, et la
comptabilise. À jouer sur une base de recette, jamais sur une base client.
