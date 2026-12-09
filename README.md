# agent-tools

Per-project dev containers. One container per project, each with its own
port block, conda volume and OpenCode session database. Shared read-only
config and guardrail plugins; a small Python CLI plus sqlite registry
generates one compose project per instance.

## Requirements

- Linux host with docker + docker compose v2
- Python 3 (stdlib only)
- Image built from [`image/Dockerfile`](image/Dockerfile):
  Debian slim with [OpenCode](https://github.com/anomalyco/opencode),
  Miniconda, Node/npm, gcc/g++/cmake

## Install

```bash
git clone https://github.com/mikecovlee/agent-tools.git
ln -sfn "$PWD/agent-tools/bin/agent-tools" ~/bin/agent-tools
cd agent-tools/image && docker build -t agent-tools:2.4.6 .   # see build args below
```

### Build args

| ARG | Default | Purpose |
|---|---|---|
| `OC_VERSION` | `2.4.6` | OpenCode release to install |
| `PROXY` | *(empty)* | HTTP(S) proxy for build-time downloads |
| `MINICONDA_URL` | anaconda.com | Miniconda installer URL |
| `CONDA_MIRROR` | *(empty)* | e.g. `https://mirrors.tuna.tsinghua.edu.cn/anaconda` |
| `PIP_INDEX` | *(empty)* | e.g. `https://pypi.tuna.tsinghua.edu.cn/simple` |

## Runtime layout (created on first use, NOT in this repo)

```
$AGENT_TOOLS_HOME/            (default ~/agent-tools, mode 700)
├── agent-tools.db            # sqlite registry (instances + shared password)
├── .env                      # optional KEY=VALUE config overrides
├── config/                   # shared opencode.jsonc, mounted :ro
├── jev-plugin/               # guardrail plugin source, mounted :ro
├── cache/                    # shared npm plugin cache (rw)
├── webui/                    # rendered nginx.conf (600), dashboard, compose
└── instances/<ID>/           # generated compose project, deleted on rm
    ├── docker-compose.yml    # mode 600 — contains the shared password
    └── README.md
```

## Commands

```
agent-tools create <PATH>        # new dev container for a project dir
agent-tools list                 # ID | PORTS | STATUS | WORKDIR
agent-tools attach <ID>          # opencode TUI (--shell for plain bash)
agent-tools regenerate <ID>      # rewrite compose from current template + recreate
agent-tools reset <ID> [--wipe]  # rebuild container; --wipe drops volumes
agent-tools remove <ID> [--purge]    # destroy instance; --purge drops volumes
agent-tools ports                # port block map
agent-tools logs <ID>            # background opencode serve log
agent-tools passwd               # shared opencode web password
agent-tools status [--json]      # instances + docker/serve state
agent-tools webui <ACTION>       # web panel: up|down|restart|build|reload|status
```

## Web UI

`agent-tools webui up` runs one container (nginx + a small stdlib python API,
build from [`webui/Dockerfile`](webui/Dockerfile)) that serves every
instance's own OpenCode web UI through a **single port** — no per-instance
ports, subdomains or TLS names needed (works with one plain HTTP tunnel):

```
http://HOST:8700/panel/      management dashboard (create/reset/regenerate/
                             remove/logs, live state, typed confirmations)
http://HOST:8700/switch/ID   focus that instance for this browser (cookie)
http://HOST:8700/            the focused instance's OpenCode web UI, at the
                             origin root its router requires — assets, REST,
                             SSE and PTY websockets all pass through nginx
http://HOST:8700/leave       drop focus, back to the panel
```

The shared OpenCode web password is injected by nginx (`Authorization` header
from the rendered config, mode 600), so browsers never learn it. The instance
map and auth header are regenerated from the sqlite registry by
`webui/render.py`; `create` / `remove` / `regenerate` hot-reload a running
webui automatically (`agent-tools webui reload` also works by hand).

Notes:
- One browser profile focuses **one instance at a time** (focus is a cookie;
  the OpenCode app insists on living at the origin root, so path-prefix
  hosting of several instances is not possible — see opencode#61624 for
  native `--base-path`). Use a second browser/incognito for parallel views.
- The panel and API have **no built-in auth**: put whatever authentication
  your entry point provides in front (reverse proxy, VPN, tunnel).
  On a trusted LAN it is meant to be open.
- The container needs `/var/run/docker.sock` + `$AGENT_TOOLS_HOME` + the repo
  mounted (see `webui/docker-compose.yml.tmpl`), so it can run the same
  `agent-tools` CLI for management actions.

## Configuration

Via environment or `$AGENT_TOOLS_HOME/.env`:

| Key | Default | Meaning |
|---|---|---|
| `AGENT_TOOLS_HOME` | `~/agent-tools` | runtime directory |
| `AGENT_TOOLS_IMAGE` | `agent-tools:2.4.6` | image:tag for instances |
| `AGENT_TOOLS_PORTS` | `6000-7999` | allocatable port range |
| `AGENT_TOOLS_BLOCK` | `10` | ports per instance |
| `AGENT_TOOLS_HOST` | first `hostname -I` | host IP shown in URLs |
| `AGENT_TOOLS_NPM_REGISTRY` | *(upstream)* | npm mirror injected into instances |
| `AGENT_TOOLS_WEBUI_PORT` | `8700` | webui entry port (panel + focused app) |
| `AGENT_TOOLS_WEBUI_BACKEND` | `8711` | panel API port (loopback only) |

## Conventions

- Instance ID: `<dirname>-<4hex>`; container `dev-<ID>`;
  volumes `<ID>-conda`, `<ID>-db`.
- The project directory passed to `create` is mounted at
  `/workspace/<dirname>` (basename). `/workspace` itself is the
  container's own layer: the generated `AGENTS.md` contract lives there
  and never inside a project directory.
- `regenerate` re-renders an instance's compose file from the current
  template and recreates the container; ids, ports and volumes are kept.
- Within each port block, the first port is the auto-started
  `opencode serve` (Web UI/API, HTTP basic auth user `opencode`);
  the remaining ports are free for project services (bind `0.0.0.0`).
- `~/.config/opencode` inside containers is re-materialized from the
  shared config at every start; container-side edits never reach the host.
- Reset keeps both volumes (code, sessions, conda envs survive rebuilds);
  only `rm --purge` / `reset --wipe` destroy them.

## Security notes

- The generated `docker-compose.yml` contains the shared OpenCode web
  password in plaintext (mode 600). Anyone who can read files as your
  user or run `docker` can obtain it. Do not use on shared hosts.
- `AGENT_SERVE_PORT` binds `0.0.0.0` — the Web UI/API is reachable from
  every network the host is attached to. Firewalls accordingly.
- Instances run as root inside the container and mount a host directory
  at `/workspace`; treat that directory as writable by the container.

## License

MIT
