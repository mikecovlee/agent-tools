#!/bin/sh
set -e

# (re)render nginx.conf from the mounted agent-tools sqlite registry so the
# container always starts with a current instance map.
WSRC=$(dirname "$AGENT_TOOLS_RENDER")   # live repo webui/ when mounted, else baked
[ -f "$WSRC/backend.py" ] || WSRC=/opt/agent-tools/webui

python3 "$AGENT_TOOLS_RENDER" --out "$AGENT_TOOLS_WEBUI_DIR" \
  || echo "webui: render failed (is \$AGENT_TOOLS_HOME mounted with a registry?)" >&2

# management API on loopback only; nginx proxies /hub/api to it.
# respawn if it ever dies — the console must not lose the panel API.
# (set +e: the inherited errexit would kill the loop on the first crash)
(
  set +e
  while :; do
    python3 "$WSRC/backend.py"
    echo "webui: backend exited ($?), respawning in 1s" >&2
    sleep 1
  done
) &

exec nginx -g 'daemon off;' -c "$AGENT_TOOLS_WEBUI_DIR/nginx.conf"
