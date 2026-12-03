#!/usr/bin/env bash
# ==============================================================================
# Shared environment, --project parser, tool discovery, and config loader
# for platform/flow/*.sh (OpenSUSI/OpenSUSI_AI_MPW_TR2027_TEST Aggregation Site)
# ==============================================================================
set -euo pipefail

export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp}"

FLOW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export REPO_ROOT="$(cd "${FLOW_DIR}/../.." && pwd)"
cd "${REPO_ROOT}"

# Parse optional --project <dir> argument
while [[ $# -gt 0 ]]; do
    case "$1" in
        --project)
            export PROJECT_DIR="$2"
            shift 2
            ;;
        --project=*)
            export PROJECT_DIR="${1#*=}"
            shift
            ;;
        *)
            shift
            ;;
    esac
done

if [[ -z "${PROJECT_DIR:-}" ]]; then
    echo "ERROR: Specify target project via --project designs/<project_id> or PROJECT_DIR=designs/<project_id>" >&2
    exit 1
fi

# Load design.yaml & active TR-1um pdk.yaml into environment variables
eval "$(python3 platform/scripts/config_loader.py --project "${PROJECT_DIR}" --shell)"

mkdir -p "${OUTPUT_ABS_DIR}/work" "${OUTPUT_ABS_DIR}/gds" "${OUTPUT_ABS_DIR}/reports" "${OUTPUT_ABS_DIR}/logs" "${OUTPUT_ABS_DIR}/package"

# Derive OpenROAD GRT/DRT LEF, cell_info.json, and normalized Liberty from libs.ref/
if [[ -n "${PDK_CELLS_LEF_SRC:-}" && -f "${PDK_CELLS_LEF_SRC}" ]]; then
    python3 platform/scripts/tr1um_prep_views.py --project "${PROJECT_DIR}" >/dev/null
fi

# Tool discovery (supports Linux EDA container, GCP Batch, and macOS local PoC)
export YOSYS_BIN="${YOSYS_BIN:-$(command -v yosys || true)}"
export OPENROAD_BIN="${OPENROAD_BIN:-$(command -v openroad || true)}"
export IVERILOG_BIN="${IVERILOG_BIN:-$(command -v iverilog || true)}"
export VVP_BIN="${VVP_BIN:-$(command -v vvp || true)}"

if [[ -z "${KLAYOUT_BIN:-}" ]]; then
    if command -v klayout >/dev/null 2>&1; then
        export KLAYOUT_BIN="$(command -v klayout)"
    elif [[ -x "/Applications/klayout.app/Contents/MacOS/klayout" ]]; then
        export KLAYOUT_BIN="/Applications/klayout.app/Contents/MacOS/klayout"
    else
        export KLAYOUT_BIN=""
    fi
fi

require_tool() {
    local name="$1"
    local bin="$2"
    if [[ -z "${bin}" || ! -x "${bin}" ]]; then
        echo "ERROR: Required EDA tool '${name}' not found." >&2
        exit 1
    fi
}
