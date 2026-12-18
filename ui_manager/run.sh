#!/usr/bin/with-contenv bashio
set -euo pipefail
python3 /build_metadata.py --log || true
exec python3 /web.py
