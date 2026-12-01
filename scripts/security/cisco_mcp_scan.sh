
#!/usr/bin/env bash

set -Eeuo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT"

TOOLS_FILE="reports/tools.json"
REPORT_FILE="reports/cisco-mcp-scan.json"
GENERATOR="scripts/generate_mcp_tools.py"

echo "========================================"
echo "       CISCO MCP SECURITY SCAN"
echo "========================================"

# 1. Verify prerequisites
for command in python mcp-scanner jq; do
    if ! command -v "$command" >/dev/null 2>&1; then
        echo "ERROR: Required command not found: $command"
        exit 1
    fi
done

if [[ ! -f "$GENERATOR" ]]; then
    echo "ERROR: MCP tools generator not found: $GENERATOR"
    exit 1
fi

mkdir -p reports

# 2. Generate MCP tools snapshot
echo "[1/3] Generating MCP tools snapshot..."

python "$GENERATOR"

if [[ ! -s "$TOOLS_FILE" ]]; then
    echo "ERROR: MCP tools snapshot is missing or empty."
    exit 1
fi

if ! jq -e '.tools | type == "array" and length > 0' \
    "$TOOLS_FILE" >/dev/null; then
    echo "ERROR: Invalid MCP tools JSON."
    exit 1
fi

TOOL_COUNT=$(jq '.tools | length' "$TOOLS_FILE")
echo "Discovered MCP tools: $TOOL_COUNT"

# 3. Run Cisco MCP Scanner
echo "[2/3] Running Cisco MCP Scanner (YARA)..."

if ! mcp-scanner \
    --analyzers yara \
    --format raw \
    static \
    --tools "$TOOLS_FILE" \
    > "$REPORT_FILE"; then
    echo "ERROR: Cisco MCP Scanner execution failed."
    exit 1
fi

if [[ ! -s "$REPORT_FILE" ]] || ! jq -e '.scan_results | type == "array"' \
    "$REPORT_FILE" >/dev/null; then
    echo "ERROR: Scanner returned an invalid report."
    exit 1
fi

# 4. Enforce security gate
echo "[3/3] Evaluating security findings..."

SCANNED_COUNT=$(jq '.scan_results | length' "$REPORT_FILE")

if [[ "$SCANNED_COUNT" -eq 0 ]]; then
    echo "ERROR: Scanner returned no results."
    exit 1
fi

if [[ "$SCANNED_COUNT" -ne "$TOOL_COUNT" ]]; then
    echo "ERROR: Not all MCP tools were scanned."
    echo "Expected: $TOOL_COUNT | Scanned: $SCANNED_COUNT"
    exit 1
fi

UNSAFE_COUNT=$(jq \
    '[.scan_results[] | select(.is_safe != true or .status != "completed")] | length' \
    "$REPORT_FILE")

if [[ "$UNSAFE_COUNT" -gt 0 ]]; then
    echo "SECURITY GATE FAILED: $UNSAFE_COUNT unsafe or incomplete results."

    jq -r '
        .scan_results[]
        | select(.is_safe != true or .status != "completed")
        | "Tool: \(.tool_name // "unknown")\nStatus: \(.status)\nSafe: \(.is_safe)\nFindings: \(.findings)\n"
    ' "$REPORT_FILE"

    exit 1
fi

echo "========================================"
echo "CISCO MCP SECURITY SCAN PASSED"
echo "Tools scanned: $SCANNED_COUNT"
echo "Unsafe tools: 0"
echo "Report: $REPORT_FILE"
echo "========================================"
