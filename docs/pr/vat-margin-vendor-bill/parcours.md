# Parcours de validation : facture fournisseur électronique hors régime (tâche #12302)

**Base** : une base française avec le plan comptable `fr` et `l10n_fr_vat_on_margin` mis
à jour en 18.0.2.3.0 (`-u`), `account_edi_ubl_cii` installé. **Surfaces** : import d'une
facture fournisseur électronique (UBL) depuis la liste des factures fournisseurs. Hors
périmètre : devis, commandes fournisseurs et déclaration de TVA sur marge (inchangés),
caisse (PDV) et billetterie (les trois types de programme ne sont pas touchés : le
régime vise les dossiers vendus par devis). **Dimensions** : taux 20 %, 10 % et 5,5 %
(test automatique) ; société existante (migration) et société neuve (plan chargé après
le module, test automatique).

Le « régime de la marge » est la TVA des agences de voyages : la TVA payée aux
prestataires n'est pas récupérable. Ses taxes d'achat « non déductible » passaient avant
les taxes françaises ordinaires : toute facture fournisseur électronique à 20 %, même
d'un fournisseur ordinaire, recevait la TVA non déductible.

1. Comptabilité > Fournisseurs > Factures, « Téléverser » une facture UBL à 20 % d'un
   fournisseur ordinaire (`parcours.py` la génère et la téléverse).
2. Attendu : la ligne porte une TVA 20 % déductible (20% G ou 20% S), jamais la taxe non
   déductible du régime de la marge (`facture-importee-avant.png`,
   `facture-importee-apres.png`).
3. Contrôle : Comptabilité > Configuration > Taxes, les taxes « régime de la marge » ont
   la séquence 50 (celles du plan français 9 à 11), sauf une séquence déjà changée à la
   main, qui est gardée.
4. Une facture sous la position « Forfait, régime de la marge » reçoit toujours la taxe
   non déductible (la position la remplace, l'ordre n'y change rien).

Rejouer :
`PARCOURS_URL=… PARCOURS_DB=… PARCOURS_LOGIN=… PARCOURS_PASSWORD=… python3 parcours.py <dossier>`.
