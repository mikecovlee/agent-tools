#!/usr/bin/env bash
set -euo pipefail

# materialize shared config (host copy is the source of truth)
mkdir -p /root/.config/opencode
if [ -d /opt/agent/config ]; then
  cp -f /opt/agent/config/*.jsonc /root/.config/opencode/ 2>/dev/null || true
fi

# seed conda on first start
if [ ! -x /opt/conda/bin/conda ]; then
  echo "seeding /opt/conda from image..."
  mkdir -p /opt/conda && cp -a /opt/miniconda-seed/. /opt/conda/
fi
export PATH=/opt/conda/bin:$PATH

# optional web ui / api on the instance's reserved port
if [ -n "${AGENT_SERVE_PORT:-}" ]; then
  nohup opencode serve --hostname 0.0.0.0 --port "$AGENT_SERVE_PORT" \
    >>/var/log/opencode-serve.log 2>&1 &
fi

exec "$@"
