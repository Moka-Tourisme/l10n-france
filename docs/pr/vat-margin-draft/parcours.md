# Parcours de validation : TVA sur marge, mois en brouillon et marge négative (tâche #12302)

**Base** : une base française avec le plan comptable `fr`, `l10n_fr_vat_on_margin` mis à
jour en 18.0.2.2.0 (`-u`). **Surfaces** : période de TVA sur marge (formulaire, bouton
Calculer, bouton Comptabiliser), relevé imprimable de la période (PDF). Hors périmètre :
devis, factures et paiements (inchangés), caisse (PDV) et billetterie (les trois types
de programme ne sont pas touchés). **Dimensions** : champs `Date` sans heure, donc sans
fuseau ; dates et montants lus en fr_FR ; exercice civil (fin au 31 décembre).

Une « période » est la déclaration d'un mois ; la « marge » est ce qu'encaisse l'agence
moins ce qu'elle paie aux prestataires. Une marge négative n'est pas remboursée : elle
se déduit des mois suivants.

1. `parcours.py` prépare un forfait payé en mars 2027, une facture d'hôtel payée en
   avril et une autre en décembre, puis la période de mars qu'il calcule et laisse en
   brouillon.
2. Avril, bouton « Calculer » : message « TVAM/2027/03 est encore en brouillon :
   comptabilisez-la avant de calculer TVAM/2027/04 », rien n'est calculé
   (`brouillon-bloque-apres.png` ; avant : les 1 200 € de mars étaient recomptés en
   avril et la TVA apparaissait deux fois, `brouillon-recompte-avant.png`).
3. Comptabiliser mars, puis calculer avril : marge de -600 €, aucune TVA, pas
   d'écriture. Un encadré dit « aucune TVA n'est due et aucune écriture n'est créée.
   600,00 € sont reportés sur la période suivante » (`mois-negatif-apres.png` ; avant :
   aucun message, `mois-negatif-avant.png`). Comptabiliser avril : la période passe à «
   Comptabilisée » sans écriture, et la note est reprise dans le fil de discussion.
4. Imprimer avril : le relevé reprend la période, les encaissements, les dépenses, les
   reports, la marge, le message et le détail par dossier (`releve-apres.png`,
   `releve-avril-2027.pdf`).
5. Décembre (fin d'exercice), calculé : report entrant 600 €, marge de -1 200 €, et
   l'encadré donne « Fin d'exercice : 1 200,00 € restent à imputer sur la marge des
   périodes suivantes » (`fin-exercice-apres.png`). Le report n'a pas de limite de durée
   et passe d'un exercice au suivant (un test le vérifie sur janvier).

Rejouable par `docs/pr/vat-margin-draft/parcours.py <dossier de sortie>` (variables
`PARCOURS_URL`, `PARCOURS_DB`, `PARCOURS_LOGIN`, `PARCOURS_PASSWORD` ;
`PARCOURS_AVANT=1` pour rejouer sur l'ancien code). Le script efface les périodes de la
société avant de commencer : à jouer sur une base de recette, jamais sur une base
client.
