#!/usr/bin/env bash
# Fast iteration: incremental app build, optional flash. Usage:
#   ./rebuild.sh          build only
#   ./rebuild.sh flash    build, then flash the app via mosaico.py and follow logs
#   ./rebuild.sh clean    wipe build/ and sdkconfig, then build
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
IDF="${IDF_PATH:-$HOME/esp/esp-idf}"
. "$IDF/export.sh" >/dev/null 2>&1

cd "$ROOT/firmware"
if [ "${1:-}" = "clean" ]; then rm -rf build sdkconfig; fi
[ -f build/CMakeCache.txt ] || idf.py reconfigure
# App only: the retained Mosaico bootloader is already on the device.
idf.py -DCCACHE_ENABLE=1 app
ls -lh build/carebuddy.bin

if [ "${1:-}" = "flash" ]; then
  cd "$ROOT/../esp-mosaico-vibe"
  python3 mosaico.py iris app-flash --project "$ROOT/firmware" --monitor
fi
