# Parcours de validation : TVA sur marge, socle fiscal (tâche #12302)

**Base** : une base française avec le plan comptable `fr` déjà chargé (sprint ou base de
test), module `l10n_fr_vat_on_margin` mis à jour (`-u`). **Surfaces** : facture client
(écran, PDF, XML UBL), position fiscale, taxes, réglages comptables. Hors périmètre de
ce lot : devis, commande fournisseur, période et écriture de TVA (lots suivants), caisse
(PDV), billetterie (les trois types de programme ne sont pas touchés). **Dimensions** :
dates affichées au format de la langue (fr_FR), aucune date calculée par le module.

1. Comptabilité > Configuration > Positions fiscales : ouvrir « Forfait, régime de la
   marge ». Attendu : case « TVA sur marge » cochée, six correspondances de taxes (3
   ventes vers « 0 % régime de la marge (voyages) », 3 achats vers « … non déductible
   »).
2. Comptabilité > Configuration > Taxes, chercher « marge » : « 0 % régime de la marge
   (voyages) » (vente, motif d'exonération `VATEX_EU_D`, catégorie `E`, mention légale
   dans « Mentions juridiques »), trois taxes d'achat non déductibles, « 0 % régime de
   la marge (prestataire sans TVA) » et « TVA 20 % sur marge (OD) ».
3. Comptabilité > Configuration > Paramètres, bloc « TVA sur marge » : journal
   d'opérations diverses, comptes 706500 et 706510, taxe « TVA 20 % sur marge (OD) »
   préremplis.
4. Créer une facture client sans position fiscale, une ligne de 1 200 € avec la taxe «
   20 % S » : total 1 440 €, TVA 240 €, aucune mention (état de référence,
   `facture-pdf-avant.png`).
5. Créer la même facture avec la position « Forfait, régime de la marge » (les lignes
   prennent la taxe 0 % marge et le compte 706500), valider. Attendu : total 1 200 €,
   ligne « Régime particulier agences de voyages 0,00 € », mention « Régime
   particulier - Agences de voyages (art. 266-1-e et 242 nonies A, annexe II CGI) » sous
   la ligne, sans « Option pour le paiement de la taxe d'après les débits »
   (`facture-pdf-apres.png`).
6. Exporter le XML UBL de la facture (Peppol BIS 3) : `TaxCategory/ID` = `E`,
   `TaxExemptionReasonCode` = `VATEX-EU-D`, `TaxExemptionReason` = la mention légale,
   `TaxAmount` = 0.00 (`ubl-regime-marge.xml`).
7. Enregistrer le paiement de la facture : elle passe à « Payé », aucune écriture de TVA
   n'est créée.

Rejouable par `docs/pr/l10n-fr-vat-on-margin-socle/parcours.py` (variables
`PARCOURS_URL`, `PARCOURS_DB`, `PARCOURS_LOGIN`, `PARCOURS_PASSWORD`,
`PARCOURS_INVOICE_BEFORE`, `PARCOURS_INVOICE_AFTER`).
