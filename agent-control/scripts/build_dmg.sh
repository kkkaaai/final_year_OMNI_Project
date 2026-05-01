#!/bin/bash
# Build OMNIFT.app with bundled Python backend and package as DMG.
# Usage: ./scripts/build_dmg.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_ROOT/build"
APP_NAME="OMNIFT 2.0"
DMG_NAME="OMNIFT-2.0-Installer"

echo "=== Phase 1: Bundle backend ==="
"$SCRIPT_DIR/bundle_backend.sh"

echo ""
echo "=== Phase 2: Generate Xcode project ==="
if command -v xcodegen &>/dev/null; then
    (cd "$PROJECT_ROOT/mac-app" && xcodegen generate)
else
    echo "WARNING: xcodegen not found — using existing .xcodeproj"
fi

echo ""
echo "=== Phase 3: Build Swift app ==="
BUILD_LOG="$BUILD_DIR/xcodebuild.log"
xcodebuild \
  -project "$PROJECT_ROOT/mac-app/OMNIFT.xcodeproj" \
  -scheme OMNIFT \
  -configuration Release \
  -derivedDataPath "$BUILD_DIR/derived" \
  build \
  2>&1 | tee "$BUILD_LOG" | tail -20
echo "(Full build log: $BUILD_LOG)"

# Locate the built .app
APP_PATH="$BUILD_DIR/derived/Build/Products/Release/$APP_NAME.app"
if [ ! -d "$APP_PATH" ]; then
    echo "ERROR: Built app not found at $APP_PATH"
    exit 1
fi
echo "Built: $APP_PATH"

echo ""
echo "=== Phase 4: Inject backend resources (safety net) ==="
# project.yml postBuildScript handles this during normal builds, but we inject
# explicitly here to guarantee resources are present in standalone Release builds.
RESOURCES_DIR="$APP_PATH/Contents/Resources"
mkdir -p "$RESOURCES_DIR"
cp -R "$BUILD_DIR/Resources/python-env" "$RESOURCES_DIR/"
cp -R "$BUILD_DIR/Resources/backend" "$RESOURCES_DIR/"
cp -R "$BUILD_DIR/Resources/dashboard" "$RESOURCES_DIR/"
echo "Resources injected into $RESOURCES_DIR"

echo ""
echo "=== Phase 5: Codesign (self-signed) ==="
codesign --deep --force --sign "-" \
  --entitlements "$PROJECT_ROOT/mac-app/OMNIFT/OMNIFT.entitlements" \
  "$APP_PATH"
codesign --verify --deep --strict "$APP_PATH" && echo "Signature valid"

# For distribution with Developer ID, uncomment:
# IDENTITY="Developer ID Application: Your Name (TEAMID)"
# codesign --deep --force --options runtime \
#   --sign "$IDENTITY" \
#   --entitlements "$PROJECT_ROOT/mac-app/OMNIFT/OMNIFT.entitlements" \
#   "$APP_PATH"
# xcrun notarytool submit "$DMG_PATH" --apple-id "you@email.com" --team-id "TEAMID" --password "@keychain:AC_PASSWORD" --wait
# xcrun stapler staple "$DMG_PATH"

echo ""
echo "=== Phase 6: Create DMG ==="
DMG_PATH="$BUILD_DIR/$DMG_NAME.dmg"
rm -f "$DMG_PATH"

DMG_STAGING="$BUILD_DIR/dmg-staging"
rm -rf "$DMG_STAGING"
mkdir -p "$DMG_STAGING"
cp -R "$APP_PATH" "$DMG_STAGING/"
ln -s /Applications "$DMG_STAGING/Applications"

hdiutil create -volname "$DMG_NAME" \
  -srcfolder "$DMG_STAGING" \
  -ov -format UDZO \
  "$DMG_PATH"

rm -rf "$DMG_STAGING"

echo ""
echo "=== Done ==="
echo "DMG: $DMG_PATH"
du -sh "$DMG_PATH"
du -sh "$APP_PATH"
