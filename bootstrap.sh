#!/usr/bin/env bash
set -euo pipefail

# =========================================
#  LaTeX Editor — Bootstrap Script
# =========================================

CONTAINER_NAME="latex-editor"
IMAGE_NAME="latex-editor-app"
PORT=7777
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUTPUT_DIR="${SCRIPT_DIR}/output"

# On Windows (Git Bash / MSYS2), convert the POSIX path to a Windows path
# so Podman can understand the volume mount.
if command -v cygpath &>/dev/null; then
  OUTPUT_DIR_MOUNT="$(cygpath -w "${OUTPUT_DIR}")"
else
  OUTPUT_DIR_MOUNT="${OUTPUT_DIR}"
fi

echo ""
echo "========================================="
echo " LaTeX Editor — Bootstrap"
echo "========================================="
echo ""

# ---- Stop / remove any existing container ----
echo "Stopping any existing containers..."
podman stop "$CONTAINER_NAME" 2>/dev/null || true
podman rm -f "$CONTAINER_NAME" 2>/dev/null || true

# ---- Create output directory ----
mkdir -p "$OUTPUT_DIR"

# ---- Build the container image ----
echo "Building container image (this may take a while on first run)..."
podman build -t "$IMAGE_NAME" "$SCRIPT_DIR"

# ---- Run the container ----
echo "Starting LaTeX Editor container..."
podman run -d \
    --name "$CONTAINER_NAME" \
    -p "${PORT}:8080" \
    -v "${OUTPUT_DIR_MOUNT}:/data/output:Z" \
    "$IMAGE_NAME"

# ---- Health check ----
sleep 3
if podman ps --filter "name=$CONTAINER_NAME" --format "{{.Status}}" | grep -q "Up"; then
    echo ""
    echo "========================================="
    echo " LaTeX Editor is running!"
    echo " Open http://localhost:${PORT} in your browser"
    echo "========================================="
    echo ""
    echo " Output files are saved in: ${OUTPUT_DIR}"
    echo " To stop: podman stop ${CONTAINER_NAME}"
    echo " To view logs: podman logs ${CONTAINER_NAME}"
    echo ""
else
    echo "ERROR: Container failed to start. Check logs with:"
    echo "  podman logs ${CONTAINER_NAME}"
    exit 1
fi
