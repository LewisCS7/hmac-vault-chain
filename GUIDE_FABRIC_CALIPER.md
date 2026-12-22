# Guide de reproduction : mesurer le chaincode `hvc` sur Hyperledger Fabric avec Caliper

Ce guide retrace, étape par étape et dans l'ordre, ce qui a été fait le 22 décembre 2026 pour déployer le chaincode du prototype `hmac_vault_chain` sur un réseau Fabric de test, puis mesurer sa latence et son débit avec Hyperledger Caliper. Il permet de refaire la même chose sur un autre PC, à partir de zéro.

Tout ce qui est écrit ici a été exécuté et a fonctionné, sauf mention contraire. Les passages « Écart avec ce qui a été exécuté » signalent les rares endroits où le guide précise une option que je n'avais pas passée.

## Sommaire

1. [Résultats obtenus](#1-résultats-obtenus)
2. [Environnement de référence](#2-environnement-de-référence)
3. [Fichiers à emporter](#3-fichiers-à-emporter)
4. [Étape 1 : Windows, WSL2, Ubuntu, Docker](#4-étape-1--windows-wsl2-ubuntu-docker)
5. [Étape 2 : outils dans Ubuntu (Go, Node.js, jq)](#5-étape-2--outils-dans-ubuntu-go-nodejs-jq)
6. [Étape 3 : copier le projet et vérifier le chaincode](#6-étape-3--copier-le-projet-et-vérifier-le-chaincode)
7. [Étape 4 : installer Fabric](#7-étape-4--installer-fabric)
8. [Étape 5 : démarrer le réseau et créer le canal](#8-étape-5--démarrer-le-réseau-et-créer-le-canal)
9. [Étape 6 : déployer le chaincode](#9-étape-6--déployer-le-chaincode)
10. [Étape 7 : test de bon fonctionnement](#10-étape-7--test-de-bon-fonctionnement)
11. [Étape 8 : installer Caliper](#11-étape-8--installer-caliper)
12. [Étape 9 : lancer les mesures](#12-étape-9--lancer-les-mesures)
13. [Lecture des résultats et limites](#13-lecture-des-résultats-et-limites)
14. [Problèmes rencontrés et solutions](#14-problèmes-rencontrés-et-solutions)
15. [Arrêt et nettoyage](#15-arrêt-et-nettoyage)
16. [Ce que contient le dossier du projet](#16-ce-que-contient-le-dossier-du-projet)

---

## 1. Résultats obtenus

Banc d'essai `benchmarks/bench.yaml`, **exécuté 3 fois de suite** (21:41 à 22:13 le 22 décembre 2026) : à chaque exécution 10 rounds, 9 900 transactions, **0 échec**, environ 10 min 30 s. Réseau de test à deux organisations, politique d'endossement `AND('Org1MSP.peer','Org2MSP.peer')`, un orderer, 2 workers Caliper. La charge est en clients simultanés (`fixed-load`) : 2 workers × 5, 25 ou 50.

Les valeurs sont la **médiane des 3 exécutions**, avec entre crochets le minimum et le maximum observés.

| Round | Fonction | Clients | Transactions | Débit médian (TPS) [min – max] | Latence moyenne médiane (s) [min – max] |
|---|---|---:|---:|---|---|
| register-c10 | `EnregistrerGabarit` | 10 | 300 | 2,4 [2,4 – 2,4] | 1,79 [1,79 – 1,79] |
| register-c50 | `EnregistrerGabarit` | 50 | 600 | 77,2 [71,1 – 80,8] | 0,16 [0,15 – 0,17] |
| register-c100 | `EnregistrerGabarit` | 100 | 1 000 | 143,2 [136,8 – 147,1] | 0,16 [0,16 – 0,17] |
| read-c10 | `LireGabarit` | 10 | 2 000 | 471,9 [411,6 – 480,9] | 0,01 [0,01 – 0,01] |
| read-c50 | `LireGabarit` | 50 | 2 000 | 569,5 [509,4 – 584,8] | 0,01 [0,01 – 0,01] |
| read-c100 | `LireGabarit` | 100 | 2 000 | 534,9 [530,5 – 547,8] | 0,01 [0,01 – 0,01] |
| audit-c10 | `InscrireDecision` | 10 | 300 | 2,4 [2,4 – 2,4] | 1,79 [1,79 – 1,79] |
| audit-c50 | `InscrireDecision` | 50 | 600 | 82,0 [80,8 – 84,3] | 0,15 [0,14 – 0,15] |
| audit-c100 | `InscrireDecision` | 100 | 1 000 | 144,4 [134,2 – 145,9] | 0,16 [0,16 – 0,16] |
| revoke-c50 | `Revoquer` | 50 | 100 | 29,8 [29,5 – 30,1] | 0,25 [0,24 – 0,25] |

Le « débit » est la colonne *Throughput* de Caliper (transactions validées par seconde sur la durée du round). Une exécution préalable (première mesure, avant les répétitions) a donné des valeurs du même ordre, par exemple 81,0 TPS pour register-c50, 138,8 pour register-c100 et 449,9 pour read-c10 ; elle n'entre pas dans les médianes ci-dessus.

Sources : [caliper/results/rep/](caliper/results/rep/) (`bench-r1.clean.log`, `bench-r2.clean.log`, `bench-r3.clean.log`, rapports `bench-r*.html`, `progress.txt`, `run_all.sh`) ; première exécution : [caliper/results/bench.log](caliper/results/bench.log) et [caliper/results/bench.html](caliper/results/bench.html). Ne pas oublier les limites de la section 13 avant d'utiliser ces chiffres dans l'article.

---

## 2. Environnement de référence

Machine utilisée (portable) :

| Élément | Valeur |
|---|---|
| Système hôte | Windows 11 Professionnel, build 26300 |
| Processeur | Intel Core i5-1145G7 @ 2,60 GHz (4 cœurs, 8 threads logiques) |
| WSL | 2.6.1.0, noyau 6.6.87.2 |
| Distribution | Ubuntu 26.04.1 LTS, sous WSL2 (8 cœurs et 19 Go de RAM visibles) |
| Docker | 28.5.2, Docker Compose v2.40.3 (Docker Desktop, intégration WSL activée) |
| Go | 1.24.7 (dans Ubuntu, dans `~/tools/go`) |
| Node.js / npm | 20.20.2 / 10.8.2 (dans `~/tools/node`) |
| jq | 1.8.2 (dans `~/tools/bin`) |
| Hyperledger Fabric | 2.5.17 (pair, orderer, ccenv) ; Fabric CA 1.5.17 |
| fabric-samples | commit `5789681` (branche `main` ; voir note à l'étape 4) |
| Hyperledger Caliper | 0.6.0, liaison `fabric:2.5` (client Fabric Gateway) |
| Chaincode | Go, `fabric-contract-api-go/v2` v2.2.0 ; l'image `fabric-ccenv:2.5.17` contient Go 1.27.5 |

Pourquoi Caliper 0.6.0 et pas la 0.7.1 (dernière) : la 0.7.1 exige Node.js ≥ 22 et npm ≥ 11.5.1. La 0.6.0 prend en charge `fabric:2.5` et fonctionne avec Node 20. Si vous préférez la 0.7.1, installez Node 22 et changez la version dans `caliper/package.json` ; cela n'a pas été testé.

Prévoir de l'espace disque pour les images Docker (environ 2 Go pour Fabric), les modules Go et npm, ainsi qu'une bonne connexion pour les téléchargements. Les besoins exacts n'ont pas été mesurés.

---

## 3. Fichiers à emporter

Depuis le dossier du projet `Mesure_Fabric_Caliper` :

| Élément | Rôle |
|---|---|
| `extracted/hmac_vault_chain/` | Le prototype, avec le dossier `chaincode/` complété : `go.sum` (généré), `go.mod` (mis à jour par `go mod tidy`) et `main_test.go` (3 tests, ajoutés) |
| `hmac_vault_chain.zip` | L'original, sans `go.sum` ni tests, si vous préférez repartir du zip (voir étape 3) |
| `caliper/` | Les bancs d'essai : `package.json`, `run.sh`, `scripts/gen-network-config.sh`, `benchmarks/smoke.yaml`, `benchmarks/bench.yaml`, `workload/*.js` |

Le dossier `caliper/results/` contient les résultats de référence ; il n'est pas nécessaire pour refaire les mesures.

---

## 4. Étape 1 : Windows, WSL2, Ubuntu, Docker

Les scripts de Fabric sont en bash et ne tournent pas sous Windows natif. Il faut WSL2 avec Ubuntu, pas un redémarrage sous Linux.

**1.1. Installer Ubuntu sous WSL2.** Dans un PowerShell **ouvert en administrateur** :

```powershell
wsl --install -d Ubuntu
```

Un redémarrage peut être demandé. À la première ouverture, Ubuntu demande un nom d'utilisateur Linux et un mot de passe (le nom choisi sert dans les chemins `/home/<utilisateur>`). Il propose aussi d'envoyer des statistiques anonymes à Canonical : réponse facultative.

Vérification :

```powershell
wsl -l -v
```

La distribution `Ubuntu` doit apparaître en version 2.

**1.2. Docker Desktop.** Installer Docker Desktop pour Windows, le **démarrer**, puis : Settings → Resources → WSL integration → activer **Ubuntu**. Docker Desktop doit rester démarré pendant tout le travail (sinon : `error during connect ... dockerDesktopLinuxEngine`).

**1.3. Vérifier depuis Ubuntu.** Ouvrir un terminal Ubuntu (`wsl -d Ubuntu`) :

```bash
docker --version
docker ps          # doit répondre, même avec une liste vide
curl -sS -o /dev/null -w "%{http_code}\n" https://go.dev/dl/    # 200 attendu
```

Les étapes suivantes se font toutes **dans le terminal Ubuntu**, sauf indication contraire.

---

## 5. Étape 2 : outils dans Ubuntu (Go, Node.js, jq)

Ubuntu vient sans Go, sans Node.js et sans `jq`. Tout est installé **dans le dossier personnel**, sans `sudo`, avec vérification des empreintes SHA-256 officielles.

> **Note.** Un `npm` peut apparaître dans Ubuntu alors que Node.js est absent : c'est celui de Windows, vu par l'interopérabilité WSL. Il ne convient pas. L'installation ci-dessous règle cela, car son dossier passe devant dans le `PATH`.

**2.1. Go 1.24.7 et Node.js 20 :**

```bash
set -euo pipefail
T="$HOME/tools"
mkdir -p "$T/dl" && cd "$T/dl"

# --- Go 1.24.7 (empreinte lue sur go.dev) ---
GOFILE=go1.24.7.linux-amd64.tar.gz
GOSHA=$(curl -fsSL "https://go.dev/dl/?mode=json&include=all" | python3 -c "
import json,sys
for r in json.load(sys.stdin):
    if r['version']=='go1.24.7':
        for f in r['files']:
            if f['filename']=='$GOFILE': print(f['sha256'])
")
[ -n "$GOSHA" ] || { echo "empreinte Go introuvable"; exit 1; }
curl -fsSL "https://go.dev/dl/$GOFILE" -o "$GOFILE"
echo "$GOSHA  $GOFILE" | sha256sum -c -
rm -rf "$T/go" && tar -C "$T" -xzf "$GOFILE"

# --- Node.js 20 LTS (dernière 20.x ; empreinte lue sur nodejs.org) ---
curl -fsSL https://nodejs.org/dist/latest-v20.x/SHASUMS256.txt -o SHASUMS256.txt
LINE=$(grep 'linux-x64.tar.xz$' SHASUMS256.txt)
NODEFILE=$(echo "$LINE" | awk '{print $2}')
curl -fsSL "https://nodejs.org/dist/latest-v20.x/$NODEFILE" -o "$NODEFILE"
echo "$LINE" | sha256sum -c -
rm -rf "$T/node" && mkdir "$T/node" && tar -C "$T/node" --strip-components=1 -xJf "$NODEFILE"
```

**2.2. `jq` 1.8.2** (le script `network.sh` en a besoin ; sans lui, la création du canal échoue, voir section 14) :

```bash
mkdir -p "$HOME/tools/bin" "$HOME/tools/dl" && cd "$HOME/tools/dl"
REL=https://github.com/jqlang/jq/releases/latest/download
curl -fsSL -o jq-linux-amd64 "$REL/jq-linux-amd64"
curl -fsSL -o sha256sum.txt "$REL/sha256sum.txt"
grep ' jq-linux-amd64$' sha256sum.txt | sha256sum -c -
install -m 0755 jq-linux-amd64 "$HOME/tools/bin/jq"
```

**2.3. Mettre les outils dans le `PATH`** (une seule fois) :

```bash
cat >> "$HOME/.profile" <<'EOF'
# >>> fabric-tools >>>
export PATH="$HOME/tools/go/bin:$HOME/tools/node/bin:$HOME/tools/bin:$PATH"
# <<< fabric-tools <<<
EOF
. "$HOME/.profile"
go version      # go1.24.7 linux/amd64
node --version  # v20.20.2
jq --version    # jq-1.8.2
```

Dans un nouveau terminal Ubuntu, `~/.profile` est relu automatiquement. Si un outil est « introuvable », exécuter `. ~/.profile`.

---

## 6. Étape 3 : copier le projet et vérifier le chaincode

**3.1. Copier le projet sur le disque Linux.** Ne pas travailler sous `/mnt/d/...` : les montages Windows sont lents, posent des problèmes de droits et de chemins avec Docker, et fausseraient les mesures.

```bash
mkdir -p "$HOME/fabric-work"
cp -r /mnt/d/<dossier>/Mesure_Fabric_Caliper/extracted/hmac_vault_chain "$HOME/fabric-work/"
```

Adapter le chemin `/mnt/d/...` à l'emplacement du projet sur l'autre PC (le lecteur `D:` devient `/mnt/d`).

*Variante à partir du zip seul* (sans `go.sum` ni tests ; non testée sous cette forme : j'avais dézippé avec Python sous Windows) :

```bash
python3 -m zipfile -e /chemin/vers/hmac_vault_chain.zip "$HOME/fabric-work/"
cd "$HOME/fabric-work/hmac_vault_chain/chaincode" && go mod tidy
```

`go mod tidy` génère le `go.sum` manquant et ajoute quelques dépendances indirectes. Le fichier `main_test.go` n'est alors pas présent : le prendre dans `extracted/`.

**3.2. Compiler, analyser et tester le chaincode :**

```bash
cd "$HOME/fabric-work/hmac_vault_chain/chaincode"
go build ./... && echo "build OK"
go vet ./...   && echo "vet OK"
go test ./...                       # ok  hvc-chaincode
go mod vendor && du -sh vendor && rm -rf vendor   # même étape que `network.sh deployCC`
```

Résultat obtenu : `build OK`, `vet OK`, tests passés, `vendor` de 20 Mo.

Les trois tests (`main_test.go`) utilisent un faux registre en mémoire. Ils vérifient que `contractapi.NewChaincode` accepte les trois contrats (cette validation a lieu au démarrage et ne se voit pas à la compilation), puis la logique d'enregistrement, de refus des doublons, de révocation, de versions et d'audit.

---

## 7. Étape 4 : installer Fabric

```bash
mkdir -p "$HOME/fabric-work/fabric-install" && cd "$HOME/fabric-work/fabric-install"
curl -fsSL https://raw.githubusercontent.com/hyperledger/fabric/main/scripts/install-fabric.sh -o install-fabric.sh
chmod +x install-fabric.sh
less install-fabric.sh      # facultatif : relire le script avant de l'exécuter
./install-fabric.sh docker samples binary
```

Ce que fait le script : tire les images Docker de Fabric (pair, orderer, `ccenv`, `baseos`) et de Fabric CA, clone `fabric-samples` dans `fabric-samples/`, et télécharge les binaires (`peer`, `configtxgen`, etc.) dans `fabric-samples/bin/`. Les images pèsent environ 2 Go au total.

> **Écart avec ce qui a été exécuté.** J'ai lancé la commande sans option. Le script téléchargé le jour même avait pour valeurs par défaut Fabric **2.5.17** et Fabric CA **1.5.17**, qui sont celles obtenues. Ces valeurs par défaut peuvent changer avec le temps. Pour figer les versions, ajouter les options du script : `./install-fabric.sh --fabric-version 2.5.17 --ca-version 1.5.17 docker samples binary` (options présentes dans le script, non testées sous cette forme).

> **Note sur `fabric-samples`.** Le script clone la branche `main`. Le commit obtenu était `5789681`. Pour retrouver exactement les mêmes scripts : `git -C fabric-samples checkout 5789681`.

Vérifications :

```bash
docker images | grep hyperledger                           # peer, orderer, ccenv, baseos, ca en 2.5.17 / 1.5.17
"$HOME/fabric-work/fabric-install/fabric-samples/bin/peer" version | head -3     # v2.5.17
docker run --rm hyperledger/fabric-ccenv:2.5 go version     # go1.27.5 : supérieur à 1.24.7, donc compatible avec go.mod
```

---

## 8. Étape 5 : démarrer le réseau et créer le canal

```bash
cd "$HOME/fabric-work/fabric-install/fabric-samples/test-network"
./network.sh up createChannel -c mychannel -ca
```

Résultat attendu : `Channel 'mychannel' joined`, et six conteneurs en route : `peer0.org1.example.com`, `peer0.org2.example.com`, `orderer.example.com`, `ca_org1`, `ca_org2`, `ca_orderer`.

```bash
docker ps --format '{{.Names}}  {{.Status}}'
```

En cas d'échec : voir la section 14 (`jq`). Après une correction, repartir proprement :

```bash
./network.sh down
./network.sh up createChannel -c mychannel -ca
```

---

## 9. Étape 6 : déployer le chaincode

```bash
cd "$HOME/fabric-work/fabric-install/fabric-samples/test-network"
./network.sh deployCC -c mychannel -ccn hvc \
  -ccp "$HOME/fabric-work/hmac_vault_chain/chaincode" -ccl go \
  -ccep "AND('Org1MSP.peer','Org2MSP.peer')"
```

- `-ccn hvc` : nom du chaincode, celui utilisé par `FabricLedger` (`hvc/ledger.py`) et par Caliper.
- `-ccp` : chemin **absolu** du dossier du chaincode (celui de l'étape 3).
- `-ccep "AND(...)"` : impose l'approbation des deux organisations pour toute écriture. Je recommande de toujours la préciser, comme le fait le README du prototype.

Résultat attendu, à la fin :

```
Committed chaincode definition for chaincode 'hvc' on channel 'mychannel':
Version: 1.0, Sequence: 1, ... Approvals: [Org1MSP: true, Org2MSP: true]
Chaincode initialization is not required
```

Cette étape a compilé sans erreur le chaincode, dans l'image `fabric-ccenv`. Le chaincode Go qui « n'avait jamais été compilé » est donc maintenant compilé et déployé.

---

## 10. Étape 7 : test de bon fonctionnement

Avant Caliper, vérifier à la main avec la CLI `peer` :

```bash
cd "$HOME/fabric-work/fabric-install/fabric-samples/test-network"
export PATH="$PWD/../bin:$PATH" FABRIC_CFG_PATH="$PWD/../config"
. scripts/envVar.sh
setGlobals 1 >/dev/null 2>&1       # agir en tant que Org1

ORD="--tls --cafile $PWD/organizations/ordererOrganizations/example.com/tlsca/tlsca.example.com-cert.pem -o localhost:7050 --ordererTLSHostnameOverride orderer.example.com"
P1="--peerAddresses localhost:7051 --tlsRootCertFiles $PWD/organizations/peerOrganizations/org1.example.com/tlsca/tlsca.org1.example.com-cert.pem"
P2="--peerAddresses localhost:9051 --tlsRootCertFiles $PWD/organizations/peerOrganizations/org2.example.com/tlsca/tlsca.org2.example.com-cert.pem"
H=$(printf 'a%.0s' $(seq 64))        # fausse empreinte SHA-256 (64 caractères hexadécimaux)

# 1. Inscription endossée par les DEUX organisations : doit être VALID
peer chaincode invoke $ORD -C mychannel -n hvc $P1 $P2 --waitForEvent \
  -c "{\"function\":\"RegistreContract:EnregistrerGabarit\",\"Args\":[\"smoke1\",\"$H\",\"cid-test\",\"$H\"]}"

# 2. Lecture et statut
peer chaincode query -C mychannel -n hvc -c '{"function":"RegistreContract:LireGabarit","Args":["smoke1"]}'
peer chaincode query -C mychannel -n hvc -c '{"function":"RevocationContract:StatutGabarit","Args":["smoke1"]}'

# 3. Écriture endossée par UNE SEULE organisation : doit être rejetée
peer chaincode invoke $ORD -C mychannel -n hvc $P1 --waitForEvent \
  -c "{\"function\":\"RegistreContract:EnregistrerGabarit\",\"Args\":[\"smoke2\",\"$H\",\"cid-test\",\"$H\"]}"
```

Résultats obtenus :

| Test | Résultat |
|---|---|
| Inscription par Org1 + Org2 | `committed with status (VALID)` sur les deux pairs |
| `LireGabarit smoke1` | `{"userId":"smoke1",...,"version":1,"revoked":false}` |
| `StatutGabarit smoke1` | `actif (version 1)` |
| Inscription par Org1 seule | `ENDORSEMENT_POLICY_FAILURE` ; rien n'est écrit |
| `LireGabarit smoke2` | réponse vide ; `StatutGabarit smoke2` donne `absent` |

Point important : les fonctions s'appellent avec le **préfixe du contrat**, par exemple `RegistreContract:EnregistrerGabarit`, car le chaincode déclare trois contrats. Sans le préfixe, l'appel échoue.

L'utilisateur `smoke1` reste sur le registre ; cela ne gêne pas Caliper, dont les identifiants sont uniques (voir `workload/common.js`).

---

## 11. Étape 8 : installer Caliper

**8.1. Copier le dossier `caliper/` et installer :**

```bash
cp -r /mnt/d/<dossier>/Mesure_Fabric_Caliper/caliper "$HOME/fabric-work/caliper"
cd "$HOME/fabric-work/caliper"
chmod +x run.sh scripts/*.sh
sed -i 's/\r$//' run.sh scripts/*.sh        # supprime d'éventuelles fins de ligne Windows (CRLF)

npm install --omit=dev
npx caliper bind --caliper-bind-sut fabric:2.5
npx caliper --version                        # 0.6.0
```

`npm install --omit=dev` remplace l'option `--only=prod` du guide initial, devenue obsolète. `npm` affiche environ 68 vulnérabilités dans les dépendances de Caliper : c'est attendu avec cette version ; l'outil ne sert qu'en local, sur le réseau de test.

**8.2. Contenu du dossier `caliper/`** (déjà écrit ; rien à créer) :

| Fichier | Rôle |
|---|---|
| `package.json` | Dépend de `@hyperledger/caliper-cli` 0.6.0 |
| `scripts/gen-network-config.sh` | Génère `networks/networkConfig.yaml` (le nom de la clé privée `*_sk` n'est connu qu'après le démarrage du réseau). Utilise l'identité `User1@org1` et le profil `connection-org1.yaml` avec `discover: true` |
| `run.sh` | Régénère la configuration réseau puis lance `caliper launch manager` avec `--caliper-flow-only-test` (le réseau et le chaincode existent déjà) |
| `benchmarks/smoke.yaml` | Essai court : 4 rounds de 40 transactions |
| `benchmarks/bench.yaml` | Banc complet : 10 rounds à 10, 50 et 100 clients |
| `workload/common.js` | Génération d'identifiants uniques, fausses empreintes, requêtes |
| `workload/register.js`, `read.js`, `audit.js`, `revoke.js` | Un module de charge par fonction |

Points de conception à connaître :
- `EnregistrerGabarit` refuse un utilisateur déjà actif, donc chaque transaction d'inscription utilise un identifiant neuf (préfixe + date + numéro de worker + compteur).
- Les rounds `read` et `revoke` inscrivent d'abord des utilisateurs dans leur initialisation (`preload`). Cette phase n'est pas mesurée. Pour `revoke`, `preload` doit être ≥ `txNumber` ÷ nombre de workers.
- `InscrireDecision` reçoit un JSON avec `user_id` et une `signature` factice non vide, seules exigences du chaincode.
- Les transactions sont envoyées avec l'identité d'Org1, via le pair d'Org1 (Fabric Gateway). Les écritures ont toutes été validées avec la politique `AND` : aucune n'a échoué sur 9 900, ce qui montre que les deux organisations les ont bien endossées. Les lectures (`readOnly: true`) sont de simples requêtes, sans ordonnancement.

---

## 12. Étape 9 : lancer les mesures

**9.1. Essai court** (environ 2 min 20 s) pour vérifier que tout fonctionne :

```bash
cd "$HOME/fabric-work/caliper"
mkdir -p results
./run.sh benchmarks/smoke.yaml smoke.html 2>&1 | tee results/smoke.log
```

Résultat obtenu : 160 transactions, 0 échec, `Benchmark successfully finished!`.

**9.2. Banc complet** (environ 10 min 30 s ; ne rien lancer d'autre sur la machine pendant ce temps) :

```bash
./run.sh benchmarks/bench.yaml bench.html 2>&1 | tee results/bench.log
```

À la fin, Caliper affiche le tableau « All test results » et écrit `results/bench.html` (rapport) et `results/bench.log`. Résultat obtenu : `Total rounds: 10. Successful rounds: 10. Failed rounds: 0.`

**9.2 bis. Trois répétitions** (environ 32 min : 3 × 10 min 30 s + 2 pauses de 30 s). Le script `caliper/results/rep/run_all.sh` du projet enchaîne trois exécutions complètes et écrit l'avancement dans `results/rep/progress.txt` (la ligne `ALL DONE` marque la fin) :

```bash
cd "$HOME/fabric-work/caliper"
mkdir -p results/rep
cp /mnt/d/<dossier>/Mesure_Fabric_Caliper/caliper/results/rep/run_all.sh results/rep/
bash results/rep/run_all.sh        # laisser la fenêtre WSL ouverte jusqu'à « ALL DONE »
```

Les trois exécutions se font sur le même réseau, sans le réinitialiser (le registre grossit d'une exécution à l'autre) et avec 30 s de pause entre elles. **Attention :** un `nohup ... &` lancé depuis un appel `wsl.exe` ponctuel est tué à la fermeture de la session ; laisser le script au premier plan d'une fenêtre WSL ouverte (ou utiliser `tmux`).

**9.3. Récupérer les résultats sous Windows :**

```bash
mkdir -p /mnt/d/<dossier>/Mesure_Fabric_Caliper/caliper/results
cp results/bench.html /mnt/d/<dossier>/Mesure_Fabric_Caliper/caliper/results/
sed 's/\x1b\[[0-9;]*m//g' results/bench.log > /mnt/d/<dossier>/Mesure_Fabric_Caliper/caliper/results/bench.log   # retire les couleurs
```

---

## 13. Lecture des résultats et limites

**Ce que montrent les chiffres**
- **Écritures (inscription, journalisation, révocation).** À 10 clients, la latence moyenne est d'environ 1,8 s pour 2,4 TPS. À 50 et 100 clients, elle tombe à environ 0,15 s et le débit médian monte à 77 à 82 puis 143 à 144 TPS. Cette allure est compatible avec le réglage de l'orderer du réseau de test (`configtx/configtx.yaml`) : `BatchTimeout: 2s` et `MaxMessageCount: 10`. Un bloc est coupé quand 10 transactions sont arrivées ou après 2 s. Avec peu de clients, les blocs ne se remplissent pas et attendent presque 2 s. **Je n'ai pas isolé cet effet par une expérience** (par exemple en changeant `BatchTimeout`) : c'est une explication cohérente avec la configuration lue, pas une mesure.
- **Lectures.** Environ 470 à 570 TPS (médianes) pour 0,01 s : une requête sur un seul pair, sans ordonnancement ni consensus.
- **L'inscription et la journalisation donnent des résultats presque identiques** : 2,4 TPS pour les deux à 10 clients, 143,2 et 144,4 TPS (médianes) à 100 clients. Cela suggère que le coût propre au chaincode est faible devant celui de l'endossement par deux pairs et de l'ordonnancement ; ce n'est pas démontré par une mesure séparée.

**Limites à indiquer dans l'article**
1. **Seulement 3 répétitions** par configuration, sur un même réseau non réinitialisé : on donne médiane, minimum et maximum, mais 3 valeurs ne permettent pas un intervalle de confiance fiable. L'écart entre minimum et maximum va de 0 % (écritures à 10 clients) à environ 17 % (par exemple read-c10 : 411,6 à 480,9 TPS ; register-c50 : 71,1 à 80,8 TPS, soit 13 %). Les rounds à 10 clients en écriture sont identiques d'une exécution à l'autre (2,4 TPS, 1,79 s), ce qui est cohérent avec une latence dominée par le délai de coupure des blocs.
2. **Tout sur une seule machine** : les pairs, l'orderer, les workers Caliper et Docker partagent le même processeur (portable à 4 cœurs). Les chiffres sont indicatifs, pas représentatifs d'un déploiement réparti sur plusieurs serveurs.
3. **Un seul orderer** (Raft à un nœud) et le réglage par défaut du réseau de test : latence et débit d'écriture dépendent fortement de `BatchTimeout` et `MaxMessageCount`.
4. **On ne mesure que la partie registre.** Les empreintes et signatures sont factices. Le temps des calculs du prototype (HMAC, coffre flou, chiffrement AES-GCM) et le stockage hors chaîne (IPFS) ne sont pas inclus. `experiments/bench.py` mesure ces étapes séparément.
5. **Révocation** : un seul niveau de charge (50 clients, 100 transactions).
6. Le prototype Python n'a pas été relié à ce réseau (`FabricLedger` à la place de `LocalLedger`) : seul le chaincode a été mesuré, via Caliper.

**Pour la ligne « Transaction du registre » du tableau VII** (à adapter par l'auteur) : écritures à 100 clients simultanés, environ 143 TPS (médiane de 3 exécutions, 134 à 147) et 0,16 s de latence moyenne ; à 10 clients, 2,4 TPS et 1,8 s. Indiquer systématiquement le nombre de clients et l'environnement (réseau de test sur une machine, un orderer).

---

## 14. Problèmes rencontrés et solutions

| Problème | Message ou symptôme | Solution |
|---|---|---|
| Docker Desktop non démarré | `error during connect: ... dockerDesktopLinuxEngine: The system cannot find the file specified` | Démarrer Docker Desktop, activer l'intégration WSL pour Ubuntu |
| WSL sans distribution utilisable | `wsl -l -v` ne montre que `docker-desktop` | `wsl --install -d Ubuntu` (étape 1) |
| `jq` absent | `network.sh up createChannel` s'arrête avec `jq: command not found` puis `Failed to parse channel configuration, make sure you have jq installed`. Les conteneurs sont déjà démarrés, le canal est créé à moitié | Installer `jq` (étape 2.2), puis `./network.sh down` et relancer `./network.sh up createChannel -c mychannel -ca` |
| Go absent d'Ubuntu | `go: command not found` | Installation de l'étape 2 ; vérifier que `~/.profile` est relu |
| Caliper trop récent | La 0.7.1 exige Node ≥ 22 et npm ≥ 11.5.1 | Utiliser Caliper 0.6.0 avec Node 20 (ou installer Node 22) |
| Version de Go du chaincode | `go.mod` exige Go 1.24.7 ; le conteneur de compilation pourrait en avoir une plus ancienne | Vérifié : `fabric-ccenv:2.5.17` contient Go 1.27.5 |

---

## 15. Arrêt et nettoyage

```bash
cd "$HOME/fabric-work/fabric-install/fabric-samples/test-network"
./network.sh down          # arrête et supprime les conteneurs, les volumes et le matériel cryptographique du réseau
```

Cela efface le registre : pour refaire des mesures sur un réseau neuf, repartir de l'étape 5. Pour libérer la mémoire, on peut aussi fermer Docker Desktop. L'image `fabric-ccenv` (1 Go) et les autres images restent sur le disque (`docker image prune` ou `docker rmi` pour les supprimer).

---

## 16. Ce que contient le dossier du projet

```
Mesure_Fabric_Caliper/
├── Synthese_projet_et_guide_Fabric.docx       synthèse d'origine
├── Synthese_projet_et_guide_Fabric.md         la même synthèse, convertie en Markdown
├── Guide_reproduction_Fabric_Caliper.md       ce guide
├── hmac_vault_chain.zip                       prototype d'origine
├── extracted/hmac_vault_chain/                prototype dézippé ; chaincode/ complété (go.sum, go.mod, main_test.go)
└── caliper/
    ├── package.json, run.sh
    ├── scripts/gen-network-config.sh
    ├── benchmarks/smoke.yaml, bench.yaml
    ├── workload/common.js, register.js, read.js, audit.js, revoke.js
    └── results/smoke.html, smoke.log, bench.html, bench.log   (première exécution)
        └── rep/   bench-r1..r3.clean.log, bench-r1..r3.html, progress.txt, run_all.sh   (3 répétitions)
```

Côté Ubuntu (non copié dans le projet) : `~/tools` (Go, Node.js, jq), `~/fabric-work/fabric-install` (Fabric et `fabric-samples`), `~/fabric-work/hmac_vault_chain`, `~/fabric-work/caliper`, et un bloc `fabric-tools` ajouté à `~/.profile`.
