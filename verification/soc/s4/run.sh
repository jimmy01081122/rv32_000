#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
for phase in unit firmware model pair; do
    "verification/soc/s4/$phase.sh"
done
