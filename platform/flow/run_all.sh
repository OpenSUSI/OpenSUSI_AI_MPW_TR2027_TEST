#!/usr/bin/env bash
# ==============================================================================
# Full End-to-End TR-1um Pipeline Runner (Multi-Project Aggregation Site)
# Usage: bash platform/flow/run_all.sh --project designs/<project_id>
# ==============================================================================
set -euo pipefail

FLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${FLOW_DIR}/../.." && pwd)"
cd "${REPO_ROOT}"

PROJECT_ARG=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --project)
            PROJECT_ARG="$2"
            shift 2
            ;;
        --project=*)
            PROJECT_ARG="${1#*=}"
            shift
            ;;
        *)
            shift
            ;;
    esac
done

PROJECT_ARG="${PROJECT_ARG:-${PROJECT_DIR:-}}"
if [[ -z "${PROJECT_ARG}" ]]; then
    echo "Usage: bash platform/flow/run_all.sh --project designs/<project_id>" >&2
    exit 1
fi

echo "========================================================================"
echo " OpenSUSI OpenSUSI_AI_MPW_TR2027_TEST — Full EDA Pipeline (${PROJECT_ARG})"
echo "========================================================================"

python3 platform/scripts/verify_tool_versions.py || true

bash "${FLOW_DIR}/synth.sh" --project "${PROJECT_ARG}"
bash "${FLOW_DIR}/floorplan.sh" --project "${PROJECT_ARG}"
bash "${FLOW_DIR}/place_route.sh" --project "${PROJECT_ARG}"
bash "${FLOW_DIR}/signoff.sh" --project "${PROJECT_ARG}"

echo "=== Post-Signoff Validation & MPW Submission Packaging ==="
python3 platform/scripts/validate.py --project "${PROJECT_ARG}" --stage post
python3 platform/scripts/package.py --project "${PROJECT_ARG}"

echo "========================================================================"
echo " PIPELINE COMPLETED: PASS (${PROJECT_ARG}/reports/summary.json)"
echo "========================================================================"
