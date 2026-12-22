# Résultats — sets B de FVC2002 et FVC2004 (10 doigts × 8 empreintes par base)

Minuties extraites avec NBIS mindtct (cwsq puis mindtct ; résolution déclarée : 500 dpi, sauf
FVC2002 DB2 à 569 dpi et FVC2004 DB3 à 512 dpi). Coordonnées ramenées à 500 × 500 pixels.
Protocole P3 : 70 tentatives légitimes et 630 d'imposteurs par base.

## EER (%) sous P3

| Base | Minuties (moy.) | bozorth3, sans protection | ECC d'origine [Maurya] | HMAC proposé | HMAC + descripteurs locaux* |
| --- | --- | --- | --- | --- | --- |
| FVC2002 DB1 | 48 | 1,4 | 38,4 | 38,4 | 24,7 |
| FVC2002 DB2 | 52 | 10,1 | 37,3 | 37,3 | 17,8 |
| FVC2002 DB3 | 37 | 9,7 | 40,4 | 40,4 | 31,6 |
| FVC2002 DB4 | 41 | 8,5 | 36,6 | 36,6 | 27,3 |
| FVC2004 DB1 | 55 | 11,1 | 38,2 | 38,2 | 39,2 |
| FVC2004 DB2 | 52 | 14,2 | 45,8 | 45,8 | 29,6 |
| FVC2004 DB3 | 91 | 2,4 | 34,8 | 34,8 | 20,4 |
| FVC2004 DB4 | 51 | 13,6 | 40,4 | 40,4 | 34,2 |

\* Exploratoire : les pas de quantification ont été choisis sur ces mêmes données (résultat optimiste).

## Constats

1. ECC et HMAC donnent exactement le même EER dans les 24 configurations (8 bases × P1, P2, P3) ;
   200/200 décisions identiques entre déverrouillage réel et comptage sur chaque base.
2. Les minuties NBIS sont exploitables (bozorth3 : 1,4 à 14,2 %), mais la quantification de
   Maurya et al. sans alignement plafonne à 35–46 % : la limite vient de la méthode.
3. L'alignement sur le point singulier n'améliore pas les résultats avec NBIS.
4. Les descripteurs locaux invariants (distances et angles relatifs aux deux voisines) réduisent
   l'EER sur 7 bases sur 8, sans changer le coffre ni la sécurité HMAC.

## Attaque par table (FVC2002 DB1, 10 coffres, 624 minuties réelles)

ECC d'origine : table de 262 143 points en 8 s, 624/624 minuties retrouvées.
HMAC sans la clé : 0/624. HMAC avec la clé divulguée : 624/624.

## Temps par étape (FVC2002 DB1, médiane)

Transformation 0,11 ms ; verrouillage 1,25 ms ; chiffrement et stockage 0,16 ms ;
lecture et contrôle de H(V) 0,13 ms ; déverrouillage 0,02 ms. Registre simulé localement.
