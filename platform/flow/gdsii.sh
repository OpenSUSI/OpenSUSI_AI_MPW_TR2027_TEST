#!/usr/bin/env bash
# ==============================================================================
# Stage 4: Full-Chip GDSII Assembly (DEF -> GDSII) & LVS SPICE Netlist Generation
# Usage: bash platform/flow/gdsii.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh" "$@"

require_tool "klayout" "${KLAYOUT_BIN}"

echo "=== [1/2] Full-Chip GDSII Assembly (KLayout DEF -> GDSII: ${PROJECT_ID}) ==="
"${KLAYOUT_BIN}" -b -r platform/scripts/tr1um_def2gds.py -rd project="${PROJECT_DIR}" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/def2gds.log"

echo "=== [2/2] LVS Reference SPICE Netlist Generation ==="
python3 platform/scripts/tr1um_v2spice.py --project "${PROJECT_DIR}" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/v2spice.log"

echo "STAGE 4 (GDSII ASSEMBLY) PASS [${PROJECT_ID}]"
