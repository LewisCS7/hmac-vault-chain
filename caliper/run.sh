#!/bin/bash
# Lance un banc d'essai Caliper contre le réseau déjà démarré (chaincode hvc déployé sur mychannel).
#
# Usage : ./run.sh [benchmarks/smoke.yaml] [nom-du-rapport]
set -euo pipefail
cd "$(dirname "$0")"

BENCH="${1:-benchmarks/smoke.yaml}"
REPORT="${2:-report-$(date +%Y%m%d-%H%M%S).html}"

./scripts/gen-network-config.sh >/dev/null

npx caliper launch manager \
  --caliper-workspace ./ \
  --caliper-networkconfig networks/networkConfig.yaml \
  --caliper-benchconfig "$BENCH" \
  --caliper-report-path "results/$REPORT" \
  --caliper-flow-only-test \
  --caliper-fabric-gateway-enabled
