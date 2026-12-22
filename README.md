# Coffre flou à transformation HMAC sécurisé par blockchain — prototype

Prototype de recherche accompagnant l'article (architecture et méthodologie expérimentale).
Il remplace, dans la méthode de Maurya et al. (2025), le mappage des minuties sur courbe
elliptique par une transformation HMAC à clé secrète, et ancre H(V), le CID du coffre et H(s)
dans une blockchain permissionnée.

## Contenu

| Dossier / fichier | Rôle |
| --- | --- |
| `hvc/minutiae.py` | Lecture des minuties (.xyt) et quantification sur 18 bits |
| `hvc/field.py` | Corps fini GF(2^61 − 1), évaluation et interpolation de Lagrange |
| `hvc/vault.py` | Transformation HMAC, verrouillage et déverrouillage du coffre, H(s) |
| `hvc/storage.py` | Chiffrement AES-256-GCM, stockage hors chaîne (local ou IPFS Kubo) |
| `hvc/ledger.py` | Registre : simulation locale (`LocalLedger`) ou réseau Fabric (`FabricLedger`) |
| `hvc/system.py` | Enrôlement et vérification de bout en bout, décisions signées (Ed25519) |
| `chaincode/main.go` | Contrats Fabric : `RegistreContract`, `RevocationContract`, `AuditContract` |
| `experiments/evaluate.py` | Précision : protocoles P1, P2, P3, grille (f, k), EER |
| `experiments/protocol_ab.py` | Réglage sur les sets B, test sur les sets A : descripteurs locaux et références |
| `experiments/unlinkability.py` | Non-chaînabilité (clés indépendantes, témoin même clé) |
| `experiments/table_attack.py` | Attaque par table précalculée : ECC d'origine contre HMAC |
| `experiments/tamper.py` | Attaques par altération des données stockées |
| `experiments/bench.py` | Temps par étape (médiane et 95e centile) |
| `experiments/synthetic.py` | Base synthétique de test (sans valeur scientifique) |
| `tests/test_core.py` | Tests unitaires (`pytest`) |

## Installation

```bash
python3 -m pip install -r requirements.txt
python3 -m pytest -q tests
```

## Données

Les bases FVC2002 et FVC2004 ne sont pas redistribuées : téléchargez-les depuis le site
officiel FVC, puis extrayez les minuties avec NBIS (`mindtct`) pour obtenir un fichier
`{doigt}_{empreinte}.xyt` par image dans un dossier par base, par exemple :

```bash
for img in FVC2002/DB1_A/*.tif; do
  b=$(basename "$img" .tif); mindtct "$img" "minuties/DB1/$b"
done
```

Les images doivent être normalisées à 500 × 500 pixels à 500 dpi (voir méthodologie § 2.2).
Pour un premier essai sans les vraies bases :

```bash
python3 experiments/synthetic.py /tmp/synth
```

## Expériences

```bash
# Précision (grille f × k, EER) ; --check refait de vrais lock/unlock sur un échantillon
python3 experiments/evaluate.py minuties/DB1 --protocol P3 --check 200 --out resultats/DB1

# Attaque par table : ECC d'origine contre HMAC (environ 10 s)
python3 experiments/table_attack.py minuties/DB1 --fingers 20

# Altérations : point modifié, substitution, rejeu révoqué, journal, approbation unique
python3 experiments/tamper.py minuties/DB1 --n 50

# Temps par étape
python3 experiments/bench.py minuties/DB1 --n 100
```

## Réseau Hyperledger Fabric

1. Déployez le réseau de test Fabric avec deux organisations (`fabric-samples/test-network`).
2. Installez le chaincode :

```bash
cd chaincode && go mod tidy && cd ..
./network.sh deployCC -ccn hvc -ccp "$HOME/fabric-work/hmac-vault-chain/chaincode" -ccl go \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')"
```

La règle `AND(...)` impose l'approbation des deux organisations pour toute écriture.
3. Dans `hvc/system.py`, remplacez `LocalLedger()` par `FabricLedger()` et `LocalCAS` par
   `IPFSStore()` (nœud Kubo sur 127.0.0.1:5001).
4. Mesurez le débit et la latence avec Hyperledger Caliper : voir la section « Mesures Fabric avec Caliper » ci-dessous et `GUIDE_FABRIC_CALIPER.md` (procédure complète depuis zéro).

## Mesures Fabric avec Caliper

Banc `caliper/benchmarks/bench.yaml`, exécuté 3 fois de suite sur une seule machine
(Windows 11, WSL2 Ubuntu, Docker Desktop ; Fabric 2.5.17 ; Caliper 0.6.0 ; 2 organisations,
1 orderer Raft, politique `AND` des deux pairs ; 2 workers Caliper). Chaque exécution : 10 rounds,
9 900 transactions, 0 échec. Médiane des 3 exécutions, minimum et maximum entre crochets.

| Round | Fonction | Clients | Débit (TPS) | Latence moyenne (s) |
|---|---|---:|---|---|
| register-c10 | `EnregistrerGabarit` | 10 | 2,4 [2,4 – 2,4] | 1,79 |
| register-c50 | `EnregistrerGabarit` | 50 | 77,2 [71,1 – 80,8] | 0,16 |
| register-c100 | `EnregistrerGabarit` | 100 | 143,2 [136,8 – 147,1] | 0,16 |
| read-c10 | `LireGabarit` | 10 | 471,9 [411,6 – 480,9] | 0,01 |
| read-c50 | `LireGabarit` | 50 | 569,5 [509,4 – 584,8] | 0,01 |
| read-c100 | `LireGabarit` | 100 | 534,9 [530,5 – 547,8] | 0,01 |
| audit-c10 | `InscrireDecision` | 10 | 2,4 [2,4 – 2,4] | 1,79 |
| audit-c50 | `InscrireDecision` | 50 | 82,0 [80,8 – 84,3] | 0,15 |
| audit-c100 | `InscrireDecision` | 100 | 144,4 [134,2 – 145,9] | 0,16 |
| revoke-c50 | `Revoquer` | 50 | 29,8 [29,5 – 30,1] | 0,25 |

Chiffres indicatifs : réseau de test sur une seule machine, un seul orderer. Les rapports HTML
des 3 exécutions sont dans `caliper/results/rep/`.

## Résultats sur la base synthétique (contrôle de fonctionnement)

Ces chiffres vérifient seulement que la chaîne fonctionne ; ils ne remplacent pas les
mesures sur FVC.

* Contrôle : 200/200 décisions identiques entre déverrouillage réel et comptage.
* Attaque par table : 100 % des minuties retrouvées avec la méthode ECC d'origine (table
  construite en 8 s), 0 % avec HMAC sans la clé, 100 % si la clé a fuité.
* Altérations : 50/50 détectées ; substitution réussie 50/50 avec une base classique,
  0/50 avec la blockchain ; 25/25 rejeux révoqués rejetés ; 50/50 refus d'écriture
  approuvée par une seule organisation.

## Limites du prototype

* `LocalLedger` simule le registre ; le surcoût réel de Fabric doit être mesuré sur le réseau.
* Le chaincode compile (Go 1.24.7, `fabric-contract-api-go/v2` 2.2.0), passe `go vet` et les
  tests de `chaincode/main_test.go`, et a été déployé sur Fabric 2.5.17. `go.sum` est fourni ;
  `go mod tidy` reste nécessaire si vous changez les dépendances.
* Les mesures Caliper ne concernent que le registre : empreintes et signatures factices, pas de
  HMAC, AES ni IPFS dans la boucle. `FabricLedger` n'a pas été relié à ce réseau.
* La clé K est passée en paramètre ; en production, elle doit rester dans un TPM ou un HSM.
