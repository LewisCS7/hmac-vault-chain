# Résultats — sets A complets de FVC2000, FVC2002, FVC2004 (100 doigts × 8 empreintes)

Minuties NBIS (cwsq + mindtct), 500 dpi sauf FVC2002 DB2 (569) et FVC2004 DB3 (512), ramenées à 500 × 500.
Les images de moins de 256 px de large sont comblées avec du fond blanc (exigence de cwsq).
Protocole P3 : 700 tentatives légitimes et 69 300 d'imposteurs par base.

| Base | Minuties | bozorth3 | ECC [Maurya] | HMAC |
| --- | --- | --- | --- | --- |
| FVC2000 DB1 | 39 | 8,9 | 40,5 | 40,5 |
| FVC2000 DB2 | 54 | 4,6 | 40,2 | 40,2 |
| FVC2000 DB3 | 133 | 9,6 | 35,1 | 35,1 |
| FVC2000 DB4 | 36 | 12,8 | 39,4 | 39,4 |
| FVC2002 DB1 | 50 | 2,7 | 38,1 | 38,1 |
| FVC2002 DB2 | 54 | 7,4 | 40,7 | 40,7 |
| FVC2002 DB3 | 38 | 9,3 | 41,4 | 41,4 |
| FVC2002 DB4 | 44 | 6,4 | 41,6 | 41,6 |
| FVC2004 DB1 | 61 | 9,4 | 46,5 | 46,5 |
| FVC2004 DB2 | 53 | 9,8 | 43,7 | 43,7 |
| FVC2004 DB3 | 98 | 10,6 | 33,9 | 33,9 |
| FVC2004 DB4 | 49 | 15,5 | 43,1 | 43,1 |

- ECC et HMAC : grilles GAR/FAR identiques sur les 36 configurations (12 bases × P1, P2, P3) ;
  200/200 décisions identiques entre déverrouillage réel et comptage sur chaque base.
- Seuils au meilleur EER : 1 à 2,5 points de coïncidence sur 10 bases ; 7,3 (FVC2004 DB3) et 10,0 (FVC2000 DB3) sur les deux plus riches.
- À f = 24, k = 8 : GAR < 5 % sur 10 bases ; FVC2000 DB3 : GAR 49,4 %, FAR 21,7 % ; FVC2004 DB3 : GAR 25,0 %, FAR 5,0 %.
- Altérations (12 bases × 95 utilisateurs = 1 140) : point modifié 1 140/1 140 détecté ; substitution 1 140/1 140 réussie
  (base classique) contre 0/1 140 (blockchain) ; rejeu révoqué 564/564 rejeté ; journal modifié 1 140/1 140 détecté ;
  écriture d'une seule organisation 1 140/1 140 refusée ; toutes les chaînes intègres.
- Attaque par table (FVC2002 DB1, 100 coffres, 5 138 minuties) : ECC 5 138/5 138 en 8 s ; HMAC sans clé 0/5 138 ; clé divulguée 5 138/5 138.
- Non-chaînabilité (FVC2002 DB1) : 0/6 400 comparaisons appariées et 0/633 600 non appariées ; témoin même clé : 4 566/6 400.
- Temps (FVC2002 DB1, médiane / 95e centile, ms) : quantification+HMAC 0,09/0,22 ; verrouillage 1,18/3,02 ;
  chiffrement+stockage 0,17/0,66 ; lecture+H(V) 0,13/0,57 ; déverrouillage 0,01/0,21.

## Descripteurs locaux : réglage sur les sets B, test sur les sets A (`experiments/protocol_ab.py`)

Un seul jeu de paramètres par schéma, choisi sur les 12 sets B réunis (critère : GAR moyen à FAR ≤ 1 %, au moins 8 coïncidences),
puis appliqué sans modification aux 12 sets A. Images de B et de A disjointes (contrôle MD5).

- Descripteurs retenus : qualité ≥ 20, 5 voisines, pas de distance 8 px, pas d'angle 20°, tolérance d'un pas ; degré k fixé sur B : 33.
- Quantification d'origine : f = 30 (k fixé 20) ; avec tolérance d'une case en x, y, θ : f = 20 (k fixé 85).
- EER moyen sur A : origine 40,7 % ; avec tolérance 38,2 % ; descripteurs 24,9 % (meilleur sur 12 bases sur 12).
- GAR moyen à FAR ≤ 1 % : 6,5 % ; 10,0 % ; 38,4 %.
- Au degré fixé k = 33 : FAR ≤ 1 % sur 11 bases sur 12 (2,5 % sur FVC2000 DB3), GAR moyen 15,4 %.
- Comptage sur sorties HMAC identique au comptage sur codes bruts (12 bases) ; 1 200 vrais verrouillages/déverrouillages
  conformes, avec 8 paillettes par valeur : 22 ms (verrouillage) et 0,6 ms (déverrouillage) en moyenne.
- Détail par base : `protocole_AB.json` (`test_A`) ; réglage : `protocole_AB_reglage.json`.
- Reproduire : `python3 experiments/protocol_ab.py --out resultats/protocole_AB.json --lockcheck 50`
  (≈ 10 min pour le réglage sur 2 cœurs) ; `--reuse resultats/protocole_AB_reglage.json` refait seulement le test sur A.
