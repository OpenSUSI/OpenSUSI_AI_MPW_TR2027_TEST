#!/usr/bin/env bash
# ==============================================================================
# Stage 1: Pre-Validation & RTL Functional Simulation (iverilog / vvp)
# Usage: bash platform/flow/rtl_sim.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh" "$@"

require_tool "iverilog" "${IVERILOG_BIN}"
require_tool "vvp" "${VVP_BIN}"

echo "=== [1/2] Pre-Validation (${PROJECT_DIR}) ==="
python3 platform/scripts/validate.py --project "${PROJECT_DIR}" --stage pre

echo "=== [2/2] RTL Simulation (${DESIGN_TESTBENCH}) ==="
"${IVERILOG_BIN}" -g2005 -o "${OUTPUT_ABS_DIR}/work/sim_rtl.vvp" ${DESIGN_RTL_FILES} "${DESIGN_TESTBENCH}"
"${VVP_BIN}" "${OUTPUT_ABS_DIR}/work/sim_rtl.vvp" | tee "${OUTPUT_ABS_DIR}/logs/rtl_sim.log"
grep -q "PASS:" "${OUTPUT_ABS_DIR}/logs/rtl_sim.log"

echo "STAGE 1 (RTL_SIM) PASS [${PROJECT_ID}]"
