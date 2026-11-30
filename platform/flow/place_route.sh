#!/usr/bin/env bash
# ==============================================================================
# Stage 3: OpenROAD Global Route -> Guide Expansion -> Detailed Route -> GDS/CIR
# Usage: bash platform/flow/place_route.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh" "$@"

require_tool "openroad" "${OPENROAD_BIN}"
require_tool "klayout" "${KLAYOUT_BIN}"

PLACED_DEF="${OUTPUT_ABS_DIR}/work/${DESIGN_TOP_MODULE}_placed.def"
ROUTED_DEF="${OUTPUT_ABS_DIR}/work/${DESIGN_TOP_MODULE}_routed.def"
GUIDE_RAW="${OUTPUT_ABS_DIR}/work/route.guide"
GUIDE_EXP="${OUTPUT_ABS_DIR}/work/route_expanded.guide"
ROUTE_DRC="${OUTPUT_ABS_DIR}/reports/openroad_route_drc.rpt"

echo "=== [1/4] OpenROAD Global Route (${PROJECT_ID}) ==="
cat > "${OUTPUT_ABS_DIR}/work/run_grt.tcl" <<EOF
read_lef "${PDK_TECH_LEF}"
read_lef "${PDK_GRT_CELLS_LEF}"
read_def "${PLACED_DEF}"
set_routing_layers -signal ${PDK_METAL_LAYERS}
global_route -guide_file "${GUIDE_RAW}" -congestion_iterations 50 -allow_congestion -verbose
exit
EOF
"${OPENROAD_BIN}" -exit "${OUTPUT_ABS_DIR}/work/run_grt.tcl" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/global_route.log"

echo "=== [2/4] Routing Guide Expansion (TR-1um 2-Metal) ==="
python3 - "${GUIDE_RAW}" "${GUIDE_EXP}" <<'PYEOF'
import re, sys
from pathlib import Path

in_p, out_p = Path(sys.argv[1]), Path(sys.argv[2])
PAD, MAX_C = 81000, 1840000
rect_re = re.compile(r"^(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(METAL[12])$")
out = []
for line in in_p.read_text(encoding="utf-8").splitlines():
    m = rect_re.match(line.strip())
    if m:
        x1, y1, x2, y2, lay = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)
        out.append(f"{max(0, x1-PAD)} {max(0, y1-PAD)} {min(MAX_C, x2+PAD)} {min(MAX_C, y2+PAD)} {lay}")
    else:
        out.append(line)
out_p.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"Expanded routing guide -> {out_p} ({len(out)} lines)")
PYEOF

echo "=== [3/4] OpenROAD Detailed Route ==="
cat > "${OUTPUT_ABS_DIR}/work/run_drt.tcl" <<EOF
read_lef "${PDK_TECH_LEF}"
read_lef "${PDK_DRT_CELLS_LEF}"
read_def "${PLACED_DEF}"
read_guides "${GUIDE_EXP}"
set_routing_layers -signal ${PDK_METAL_LAYERS}
detailed_route -output_drc "${ROUTE_DRC}" -droute_end_iter 40 -verbose 1
write_def "${ROUTED_DEF}"
exit
EOF
"${OPENROAD_BIN}" -exit "${OUTPUT_ABS_DIR}/work/run_drt.tcl" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/detailed_route.log"

if [[ -s "${ROUTE_DRC}" ]]; then
    echo "ERROR: OpenROAD detailed_route reported DRC violations in ${ROUTE_DRC}" >&2
    head -n 40 "${ROUTE_DRC}" >&2
    exit 1
fi

echo "=== [4/4] Full-Chip GDSII Assembly & LVS SPICE Generation ==="
"${KLAYOUT_BIN}" -b -r platform/scripts/tr1um_def2gds.py -rd project="${PROJECT_DIR}" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/def2gds.log"
python3 platform/scripts/tr1um_v2spice.py --project "${PROJECT_DIR}" 2>&1 | tee "${OUTPUT_ABS_DIR}/logs/v2spice.log"

echo "STAGE 3 (PLACE & ROUTE) PASS [${PROJECT_ID}]"
