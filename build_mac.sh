#!/usr/bin/env bash
set -e

DMG_NAME="${DMG_NAME:-TQD-Cleaner-macOS.dmg}"
echo "=== Building TQD-Cleaner.app & ${DMG_NAME} for macOS ==="

python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt pyinstaller
(cd webui && npm ci && npm run build)
python3 tools/generate_notices.py

# Generate icon.icns from logo.png
mkdir -p TQD-Cleaner.iconset
sips -z 16 16     logo.png --out TQD-Cleaner.iconset/icon_16x16.png
sips -z 32 32     logo.png --out TQD-Cleaner.iconset/icon_16x16@2x.png
sips -z 32 32     logo.png --out TQD-Cleaner.iconset/icon_32x32.png
sips -z 64 64     logo.png --out TQD-Cleaner.iconset/icon_32x32@2x.png
sips -z 128 128   logo.png --out TQD-Cleaner.iconset/icon_128x128.png
sips -z 256 256   logo.png --out TQD-Cleaner.iconset/icon_128x128@2x.png
sips -z 256 256   logo.png --out TQD-Cleaner.iconset/icon_256x256.png
sips -z 512 512   logo.png --out TQD-Cleaner.iconset/icon_256x256@2x.png
sips -z 512 512   logo.png --out TQD-Cleaner.iconset/icon_512x512.png
sips -z 1024 1024 logo.png --out TQD-Cleaner.iconset/icon_512x512@2x.png
iconutil -c icns TQD-Cleaner.iconset -o icon.icns
rm -rf TQD-Cleaner.iconset

# Build macOS .app bundle
python3 -m PyInstaller \
  --windowed \
  --onedir \
  --name "TQD-Cleaner" \
  --icon "icon.icns" \
  --add-data "webui/dist:webui/dist" \
  --add-data "notices:notices" \
  --collect-all webview \
  --noconfirm \
  main.py

# Sign with Developer ID when SIGN_ID is provided
if [ -n "$SIGN_ID" ]; then
  codesign --force --deep --options runtime --timestamp --entitlements entitlements.plist -s "$SIGN_ID" dist/TQD-Cleaner.app
  codesign --verify --deep --strict --verbose=2 dist/TQD-Cleaner.app
fi

# Package into DMG
mkdir -p dmg_staging
cp -R "dist/TQD-Cleaner.app" dmg_staging/
cp notices/LICENSE.txt notices/THIRD_PARTY_NOTICES.txt dmg_staging/
ln -sf /Applications dmg_staging/Applications
hdiutil create -volname "TQD-Cleaner" -srcfolder dmg_staging -ov -format UDZO "${DMG_NAME}"
rm -rf dmg_staging

# Notarize + staple DMG when App Store Connect credentials are provided
if [ -n "$SIGN_ID" ] && [ -n "$APPLE_API_KEY_P8" ]; then
  codesign --force --timestamp -s "$SIGN_ID" "${DMG_NAME}"
  KEY="$(mktemp -d)/AuthKey.p8"
  printf '%s' "$APPLE_API_KEY_P8" > "$KEY"
  AUTH=(--key "$KEY" --key-id "$APPLE_API_KEY_ID" --issuer "$APPLE_API_ISSUER")
  OUT=$(xcrun notarytool submit "${DMG_NAME}" "${AUTH[@]}" --wait --output-format json)
  echo "$OUT"
  if ! echo "$OUT" | python3 -c "import json,sys; sys.exit(json.load(sys.stdin)['status'] != 'Accepted')"; then
    xcrun notarytool log "$(echo "$OUT" | python3 -c "import json,sys; print(json.load(sys.stdin)['id'])")" "${AUTH[@]}"
    exit 1
  fi
  xcrun stapler staple "${DMG_NAME}"
  rm -f "$KEY"
fi

echo "Done! Output: ${DMG_NAME}"
