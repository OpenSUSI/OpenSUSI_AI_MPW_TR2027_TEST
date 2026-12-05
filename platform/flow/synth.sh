#!/usr/bin/env bash
# ==============================================================================
# Stage 1+2 Combined Wrapper: Pre-Validate + RTL Sim -> Yosys Mapping + GL Sim
# Usage: bash platform/flow/synth.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail

FLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

bash "${FLOW_DIR}/rtl_sim.sh" "$@"
bash "${FLOW_DIR}/mapping.sh" "$@"
