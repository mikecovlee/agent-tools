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
  next=$((AGENT_SERVE_PORT + 1))
  cat > /workspace/AGENTS.md <<MD
# ${AGENT_ID} — container contract
# Generated at every start. Lives in the container layer, not in any project.

## Resources

| Path | Kind | Notes |
|---|---|---|
| \`/workspace/${AGENT_SUBDIR}\` | bind mount | host: \`${AGENT_SRC}\` — THE project, persistent on host/NAS |
| \`/opt/conda\` | docker volume \`${AGENT_ID}-conda\` | conda root, survives rebuilds |
| \`/root/.local/share/opencode\` | docker volume \`${AGENT_ID}-db\` | OpenCode sessions, auth, logs |
| \`/root/.cache/opencode\` | host dir (shared, rw) | npm plugin cache |
| \`/opt/agent/config\` | host dir (read-only) | source of ~/.config/opencode |
| \`/opt/jev-plugin\` | host dir (read-only) | jev guardrail plugin source |
| \`/workspace\` itself | container layer | ephemeral; only the contract file |

| Resource | Allocation |
|---|---|
| Ports | **${AGENT_PORTS}** exclusively. ${AGENT_SERVE_PORT} = OpenCode serve (Web UI/API, auto-started). ${next}-${pe} free for project services, MUST bind 0.0.0.0. |
| CPU / memory | none pinned - shared host pool, no cgroup limits |
| Network | default bridge; host-reachable via mapped ports only |

## Rules

- Ports outside ${AGENT_PORTS} belong to other instances - do not use.
- Python via \`conda\` (persistent volume), never apt.
- \`~/.config/opencode\` is re-materialized from the read-only shared
  config at every start: edits there are container-local and vanishing.
- Guardrail plugins (jev System-One screen, cc-safety-net) are active on
  every tool call.
- OpenCode: API+Web at http://${AGENT_HOST}:${AGENT_SERVE_PORT}
  (user \`opencode\`, shared password: \`agent-tools passwd\` on host);
  TUI: \`opencode --server http://127.0.0.1:${AGENT_SERVE_PORT}\`.
MD
fi

exec "$@"
