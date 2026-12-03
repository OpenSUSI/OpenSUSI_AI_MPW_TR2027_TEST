#!/usr/bin/env bash
# ==============================================================================
# Stage 2: TR-1um Floorplan, Placement, TAP2 Insertion, and Active Decap Fill
# Usage: bash platform/flow/floorplan.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh" "$@"

echo "=== Stage 2: Floorplan & Placement (project=${PROJECT_ID}, driver=${PDK_FLOW_DRIVER}) ==="

case "${PDK_FLOW_DRIVER}" in
    tr1um_2m)
        python3 platform/scripts/tr1um_place.py --project "${PROJECT_DIR}" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/floorplan.log"
        ;;
    *)
        echo "ERROR: Unsupported flow_driver '${PDK_FLOW_DRIVER}' in OpenSUSI_AI_MPW_TR2027_TEST." >&2
        exit 1
        ;;
esac

echo "STAGE 2 (FLOORPLAN) PASS [${PROJECT_ID}]"
