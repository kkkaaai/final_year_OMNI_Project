#!/bin/bash
# Bundle Python backend + dashboard into build/Resources/ for .app inclusion.
# Usage: ./scripts/bundle_backend.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_ROOT/build/Resources"

for cmd in python3 rsync; do
    command -v "$cmd" &>/dev/null || { echo "ERROR: $cmd not found"; exit 1; }
done
PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")

echo "=== Bundling OMNI Memory backend ==="
echo "Python: $PYTHON_VERSION"
echo "Output: $BUILD_DIR"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

# 1. Vendored Python venv (--copies, not symlinks — symlinks break inside .app bundles)
echo ">>> Creating Python venv..."
python3 -m venv --copies "$BUILD_DIR/python-env"

# 2. Embed Python.framework so bundle works on Macs without Python installed
echo ">>> Embedding Python framework..."
PYTHON_BIN="$BUILD_DIR/python-env/bin/python3"
LINKED_FRAMEWORK=$(otool -L "$PYTHON_BIN" | grep "Python.framework" | awk '{print $1}')
FRAMEWORK_DIR=$(dirname "$LINKED_FRAMEWORK")

VENV_FW_DIR="$BUILD_DIR/python-env/Python.framework"
mkdir -p "$VENV_FW_DIR"
cp "$LINKED_FRAMEWORK" "$VENV_FW_DIR/Python"
cp -R "$FRAMEWORK_DIR/Resources" "$VENV_FW_DIR/Resources"

# Rewrite python3 binary to load from bundled framework
install_name_tool -change "$LINKED_FRAMEWORK" "@executable_path/../Python.framework/Python" "$PYTHON_BIN"
install_name_tool -id "@rpath/Python.framework/Python" "$VENV_FW_DIR/Python"

# Re-sign after install_name_tool (invalidates code signature)
codesign --force --sign "-" "$PYTHON_BIN"
codesign --force --sign "-" "$VENV_FW_DIR/Python"
codesign --force --sign "-" "$VENV_FW_DIR/Resources/Python.app"

echo "   Linked to: $(otool -L "$PYTHON_BIN" | grep Python | awk '{print $1}')"

# 3. Install dependencies
echo ">>> Installing pip dependencies..."
"$BUILD_DIR/python-env/bin/pip" install --upgrade pip --quiet
"$BUILD_DIR/python-env/bin/pip" install -r "$PROJECT_ROOT/backend/requirements.txt" --quiet

# 4. Copy backend source (exclude dev artifacts)
echo ">>> Copying backend source..."
rsync -a \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.env' \
  --exclude='venv' \
  --exclude='.DS_Store' \
  "$PROJECT_ROOT/backend/" "$BUILD_DIR/backend/"

# 5. Copy dashboard static files
echo ">>> Copying dashboard..."
rsync -a \
  --exclude='.DS_Store' \
  "$PROJECT_ROOT/dashboard/" "$BUILD_DIR/dashboard/"

# 6. Strip bytecode from site-packages
echo ">>> Cleaning bytecode..."
find "$BUILD_DIR/python-env" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$BUILD_DIR/python-env" -name '*.pyc' -delete 2>/dev/null || true

# 7. Verification
echo ""
echo "=== Bundle verification ==="
echo "Python:    $("$BUILD_DIR/python-env/bin/python3" --version)"
echo "main.py:   $(test -f "$BUILD_DIR/backend/main.py" && echo OK || echo MISSING)"
echo "config.py: $(test -f "$BUILD_DIR/backend/config.py" && echo OK || echo MISSING)"
echo "dashboard: $(test -f "$BUILD_DIR/dashboard/index.html" && echo OK || echo MISSING)"
echo ""
du -sh "$BUILD_DIR"
echo "=== Bundle ready ==="
