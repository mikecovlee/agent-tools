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

# container-level contract file (never inside a mounted project)
if [ -n "${AGENT_ID:-}" ]; then
  pe=$((AGENT_SERVE_PORT + 9))
  cat > /workspace/AGENTS.md <<MD
# ${AGENT_ID} — container contract (generated at start; this file
lives in the container layer, not in any project)

- /workspace layout: mounted project(s): ${AGENT_SUBDIR}
- **Ports**: ${AGENT_PORTS} belong to THIS container ONLY.
  - ${AGENT_SERVE_PORT} is the built-in OpenCode Web UI/API (auto-started):
    http://${AGENT_HOST}:${AGENT_SERVE_PORT} (user \`opencode\`, shared
    password: agent-tools passwd on the host)
  - the rest are free for project services; they MUST bind 0.0.0.0.
  - ports outside ${AGENT_PORTS} belong to other instances - do not use.
- **Toolchains**: conda (/opt/conda, persistent), node/npm, gcc/g++/cmake,
  git. Python via \`conda\`, never apt.
- **OpenCode TUI**: \`opencode --server http://127.0.0.1:${AGENT_SERVE_PORT}\`
- **Config**: ~/.config/opencode is re-materialized from a read-only
  shared source at every start; container-side edits never reach the
  host. Guardrail plugins (jev, cc-safety-net) are active.
MD
fi

exec "$@"
