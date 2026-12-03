# Parcours : case E2 de la CA3 pour la TVA sur marge

Tâche #12302. Base : une société française avec le plan `fr_oca`, des ventes
ordinaires du mois précédent et une déclaration de TVA sur marge de ce mois
(encaissements 1 900 €, dépenses 1 600 €, marge TTC 300 €).

Surfaces : CA3 (backend, Facturation > Déclaration de TVA). Hors périmètre :
site, portail, PDV et devis (aucune vente n'est touchée, seule la CA3 lit la
déclaration de marge).

Dimensions : une CA3 mensuelle ; une déclaration de marge comptabilisée, en
brouillon, absente. Fuseau et langue sans effet (aucune date affichée).

1. Facturation > Déclaration de TVA, ouvrir la CA3 du mois (état « Lignes
   automatiques »), onglet « Lignes ».
2. Déclaration de marge **comptabilisée** : « Retour aux lignes manuelles »
   puis « Générer les lignes automatiques ». Résultat attendu : case **E2 =
   ventes non imposables ordinaires + 1 600 €** (1 400 + 1 600 = 3 000 dans la
   base de test).
3. Remettre la déclaration de marge en **brouillon**, regénérer la CA3.
   Résultat attendu : E2 sans les 1 600 €, et dans le suivi de la CA3 : « Case
   E2 : la déclaration de TVA sur marge de TVAM/… est encore en brouillon, elle
   n'est donc pas comptée. Comptabilisez-la, puis revenez aux lignes manuelles
   et générez de nouveau cette déclaration. »
4. Comptabiliser la déclaration de marge, regénérer : E2 revient à 3 000.

Captures : `ca3-avant.png` (sans la liaison), `ca3-apres.png` (avec),
`ca3-brouillon.png` et `ca3-brouillon-suivi.png` (déclaration en brouillon).
Rejouable : `parcours.py` (variables `PARCOURS_URL`, `PARCOURS_PASSWORD`,
`PARCOURS_COMPANY`, option `PARCOURS_REGENERATE=1`).
