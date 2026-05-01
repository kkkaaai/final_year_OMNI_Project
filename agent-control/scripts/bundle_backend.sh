#!/bin/bash
# Bundle Python backend + dashboard into build/Resources/ for .app inclusion.
# Usage: ./scripts/bundle_backend.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_ROOT/build/Resources"

# Prereqs
for cmd in python3 rsync; do
    command -v "$cmd" &>/dev/null || { echo "ERROR: $cmd not found"; exit 1; }
done
PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")

echo "=== Bundling OMNI-FT backend ==="
echo "Python: $PYTHON_VERSION"
echo "Project root: $PROJECT_ROOT"
echo "Output: $BUILD_DIR"

# Clean previous build
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

# 1. Create vendored Python venv with COPIES (not symlinks)
# --copies is essential: symlinks break inside .app bundles
echo ">>> Creating Python venv (--copies)..."
python3 -m venv --copies "$BUILD_DIR/python-env"

# 2. Embed Python framework so the bundle works on Macs without Python installed
# venv --copies copies the binary but it still links to the system Python.framework
echo ">>> Embedding Python framework..."
PYTHON_BIN="$BUILD_DIR/python-env/bin/python3"
LINKED_FRAMEWORK=$(otool -L "$PYTHON_BIN" | grep "Python.framework" | awk '{print $1}')
FRAMEWORK_DIR=$(dirname "$LINKED_FRAMEWORK")

# Copy the framework dylib + Python.app stub into a framework dir inside the venv
VENV_FW_DIR="$BUILD_DIR/python-env/Python.framework"
mkdir -p "$VENV_FW_DIR"
cp "$LINKED_FRAMEWORK" "$VENV_FW_DIR/Python"
cp -R "$FRAMEWORK_DIR/Resources" "$VENV_FW_DIR/Resources"

# Rewrite the python3 binary to load from the bundled framework
install_name_tool -change "$LINKED_FRAMEWORK" "@executable_path/../Python.framework/Python" "$PYTHON_BIN"

# Rewrite the framework dylib's install name
install_name_tool -id "@rpath/Python.framework/Python" "$VENV_FW_DIR/Python"

# Re-sign after rewriting (install_name_tool invalidates the code signature)
codesign --force --sign "-" "$PYTHON_BIN"
codesign --force --sign "-" "$VENV_FW_DIR/Python"
codesign --force --sign "-" "$VENV_FW_DIR/Resources/Python.app"

# Verify the rewrite worked
echo "   Linked to: $(otool -L "$PYTHON_BIN" | grep Python | awk '{print $1}')"

# 3. Install all backend dependencies
echo ">>> Installing pip dependencies..."
"$BUILD_DIR/python-env/bin/pip" install --upgrade pip --quiet
"$BUILD_DIR/python-env/bin/pip" install -r "$PROJECT_ROOT/backend/requirements.txt" --quiet

# 4. Verify sqlite-vec loaded correctly
echo ">>> Verifying sqlite-vec..."
"$BUILD_DIR/python-env/bin/python3" -c "
import sqlite3, sqlite_vec
db = sqlite3.connect(':memory:')
db.enable_load_extension(True)
sqlite_vec.load(db)
version = db.execute('select vec_version()').fetchone()[0]
print(f'sqlite-vec OK: v{version}')
"

# 5. Bundle peekaboo binary
echo ">>> Bundling peekaboo..."
PEEKABOO_BIN=$(command -v peekaboo 2>/dev/null || echo "/opt/homebrew/bin/peekaboo")
if [ -f "$PEEKABOO_BIN" ]; then
    mkdir -p "$BUILD_DIR/bin"
    cp "$PEEKABOO_BIN" "$BUILD_DIR/bin/peekaboo"
    codesign --force --sign "-" "$BUILD_DIR/bin/peekaboo"
    echo "   Copied: $PEEKABOO_BIN → $BUILD_DIR/bin/peekaboo"
else
    echo "   WARNING: peekaboo not found — AX tree features will be unavailable"
fi

# 6. Copy backend source (exclude dev artifacts)
echo ">>> Copying backend source..."
rsync -a \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.env' \
  --exclude='venv' \
  --exclude='.DS_Store' \
  --exclude='chrome-extension' \
  "$PROJECT_ROOT/backend/" "$BUILD_DIR/backend/"

# 7. Copy dashboard static files
echo ">>> Copying dashboard..."
rsync -a \
  --exclude='.DS_Store' \
  "$PROJECT_ROOT/dashboard/" "$BUILD_DIR/dashboard/"

# 8. Strip __pycache__ and .pyc from site-packages
echo ">>> Cleaning bytecode..."
find "$BUILD_DIR/python-env" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
find "$BUILD_DIR/python-env" -name '*.pyc' -delete 2>/dev/null || true

# 9. Verification summary
echo ""
echo "=== Bundle verification ==="
echo "Python:    $("$BUILD_DIR/python-env/bin/python3" --version)"
echo "main.py:   $(test -f "$BUILD_DIR/backend/main.py" && echo OK || echo MISSING)"
echo "config.py: $(test -f "$BUILD_DIR/backend/config.py" && echo OK || echo MISSING)"
echo "dashboard: $(test -f "$BUILD_DIR/dashboard/index.html" && echo OK || echo MISSING)"
echo "peekaboo:  $(test -f "$BUILD_DIR/bin/peekaboo" && echo OK || echo MISSING)"
DYLIB=$(find "$BUILD_DIR" -name 'vec0*' | head -1)
echo "vec0:      ${DYLIB:-MISSING}"
echo ""
du -sh "$BUILD_DIR"
echo "=== Bundle ready ==="
