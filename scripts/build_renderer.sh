#!/bin/sh
# Bundle the official A2UI v1.0 Lit renderer for (1) the headless L3 check -> renderer/dist/headless.js and (2) the app front end -> app/static/.
# Needs node (see docs/REPRODUCE.md); `npm ci` installs the exact versions pinned in renderer/package-lock.json.
set -e
cd "$(dirname "$0")/../renderer"
[ -d node_modules ] || npm ci
mkdir -p dist ../app/static/fonts
npx esbuild src/headless.js --bundle --format=iife --target=chrome120 --log-level=warning --outfile=dist/headless.js
if [ -f src/app.js ]; then
  npx esbuild src/app.js --bundle --format=iife --minify --target=chrome120 --log-level=warning --outfile=../app/static/pocketops.js
fi
for w in 400 500 600; do cp node_modules/@fontsource/ibm-plex-sans/files/ibm-plex-sans-latin-$w-normal.woff2 ../app/static/fonts/; done
cp node_modules/@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2 ../app/static/fonts/
cp node_modules/@fontsource/ibm-plex-sans/LICENSE ../app/static/fonts/OFL-IBM-Plex.txt
echo built renderer/dist and app/static
