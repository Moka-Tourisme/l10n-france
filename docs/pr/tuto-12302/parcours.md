# Parcours de validation : retours du tutoriel TVA sur marge (tâche #12302)

**Base** : une base française avec le plan comptable `fr` et `l10n_fr_vat_on_margin`
mis à jour en 18.0.2.1.1 (`-u`). **Surfaces** : fiche article (onglet Comptabilité),
fiche catégorie d'article, détail d'une période de TVA sur marge, facture client en PDF.
Hors périmètre : caisse (PDV) et billetterie (les trois types de programme ne sont pas
touchés), site web et portail (aucun écran nouveau). **Dimensions** : montants en euros
sans fuseau ; textes lus en français.

1. Ventes > Produits : ouvrir un article de type service, onglet « Comptabilité ».
   Attendu : une case « TVA sur marge » avec son infobulle (`article-apres.png`). La
   même case existe sur la fiche d'une catégorie d'article.
2. Cocher la case, créer une facture client avec la position « Forfait, régime de la
   marge » et cet article, sans toucher aux comptes. Attendu : la ligne est sur le
   compte 706500 (et 604500 sur une facture fournisseur), même si la catégorie de
   l'article est sur 707000 / 607000. Un article non coché (goodies) reste sur 707000.
3. Facture client et facture fournisseur de l'étape 2 payées dans le mois, puis
   Déclarations > TVA sur marge > Nouveau > Calculer, onglet « Détail ». Attendu : la
   dépense est en négatif et le total en bas du détail est la marge, 200 € pour
   1 200 € encaissés et 1 000 € payés (`detail-apres.png`, avant : 2 200 €).
4. Imprimer la facture 100 % régime. Attendu : la mention du régime des agences de
   voyages seule, sans « Option pour le paiement de la taxe d'après les débits ». Sur une
   facture qui porte aussi des goodies à 20 %, cette option reste imprimée : elle
   concerne la ligne à 20 % (`facture-apres.png`).
5. Fiche de la taxe « 0 % régime de la marge » : le motif VATEX-EU-D s'affiche en
   français (traduit par le module natif d'Odoo) ; le XML de facture électronique porte
   la mention du régime.

Rejouable par `docs/pr/tuto-12302/parcours.py <dossier de sortie>` (variables
`PARCOURS_URL`, `PARCOURS_DB`, `PARCOURS_LOGIN`, `PARCOURS_PASSWORD`) : il crée les
factures, la période et prend les captures des étapes 1, 3 et 4. À jouer sur une base de
recette, jamais sur une base client.
