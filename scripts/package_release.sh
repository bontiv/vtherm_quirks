#!/usr/bin/env bash
# Build the archive that HACS installs (`zip_release`): the content of custom_components/vtherm_quirks/.
# The root of the archive is the integration itself, so HACS can extract it into custom_components/vtherm_quirks/. The manifest is the
# one of the repository, unchanged. The archive is written to dist/ with the name of hacs.json.
# It holds the built UI module (www/), which is not committed: build it first with `cd ui && npm ci && npm run build`.
set -euo pipefail
cd "$(dirname "$0")/.."
ARCHIVE="vtherm_quirks.zip"
SOURCE="custom_components/vtherm_quirks"
MODULE="$SOURCE/www/vtherm-quirks.js"
if [ ! -f "$MODULE" ]; then
  echo "$MODULE is missing: build the UI module first (cd ui && npm ci && npm run build)" >&2
  exit 1
fi
STAGING="$(mktemp -d)"
trap 'rm -rf "$STAGING"' EXIT
# Without tests or caches: the integration only has what it needs at run time.
cp -R "$SOURCE/." "$STAGING/"
find "$STAGING" \( -name '__pycache__' -o -name 'tests' -o -name 'node_modules' \) -type d -prune -exec rm -rf {} +
find "$STAGING" \( -name '*.pyc' -o -name '*.map' -o -name '.DS_Store' \) -type f -delete
cmp "$SOURCE/manifest.json" "$STAGING/manifest.json"
mkdir -p dist
rm -f "dist/$ARCHIVE"
(cd "$STAGING" && zip -q -r -X "$OLDPWD/dist/$ARCHIVE" .)
echo "dist/$ARCHIVE"
unzip -l "dist/$ARCHIVE" | tail -1
