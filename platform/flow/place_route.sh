#!/usr/bin/env bash
# ==============================================================================
# Stage 3+4 Combined Wrapper: OpenROAD Route -> Full-Chip GDSII & LVS SPICE
# Usage: bash platform/flow/place_route.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail

FLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

bash "${FLOW_DIR}/route.sh" "$@"
bash "${FLOW_DIR}/gdsii.sh" "$@"
