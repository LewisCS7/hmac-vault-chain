#!/bin/bash
# Génère networks/networkConfig.yaml à partir du réseau test-network en cours d'exécution.
# Les chemins des clés (nom de fichier *_sk aléatoire) ne sont connus qu'après `network.sh up`.
#
# Usage : scripts/gen-network-config.sh [chemin/vers/test-network]
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
TN="${1:-$HOME/fabric-work/fabric-install/fabric-samples/test-network}"
ORG1="$TN/organizations/peerOrganizations/org1.example.com"
USER="$ORG1/users/User1@org1.example.com/msp"

KEY="$(ls "$USER"/keystore/*_sk | head -n1)"
CERT="$USER/signcerts/cert.pem"
CCP="$ORG1/connection-org1.yaml"

for f in "$KEY" "$CERT" "$CCP"; do
  [ -f "$f" ] || { echo "Fichier introuvable : $f (le réseau est-il démarré ?)" >&2; exit 1; }
done

mkdir -p "$HERE/networks"
cat > "$HERE/networks/networkConfig.yaml" <<EOF
name: hvc-test-network
version: "2.0.0"

caliper:
  blockchain: fabric

channels:
  - channelName: mychannel
    contracts:
      - id: hvc

organizations:
  - mspid: Org1MSP
    identities:
      certificates:
        - name: "User1"
          clientPrivateKey:
            path: "$KEY"
          clientSignedCert:
            path: "$CERT"
    connectionProfile:
      path: "$CCP"
      discover: true
EOF
echo "Écrit : $HERE/networks/networkConfig.yaml"
