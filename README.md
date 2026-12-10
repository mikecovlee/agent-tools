# agent-tools

Per-project dev containers. One container per project, each with its own
port block, conda volume and OpenCode session database. Shared read-only
config and guardrail plugins; a small Python CLI plus sqlite registry
generates one compose project per instance.

## Requirements

- Linux host with docker + docker compose v2
- Python 3.8+ (stdlib only)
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
├── ssh/                      # shared SSH key (id_ed25519), mounted :ro;
│                             #   materialized to ~/.ssh at every start
├── jev-plugin/               # guardrail plugin source, mounted :ro
├── cache/                    # shared npm plugin cache (rw)
├── webui/                    # rendered nginx.conf (600), dashboard, compose
└── instances/<ID>/           # generated compose project, deleted on rm
    ├── docker-compose.yml    # mode 600 — contains the shared password
    └── README.md
```

## Commands

```
agent-tools --version            # agent-tools release version
agent-tools create <PATH>        # new dev container for a project dir
agent-tools list                 # ID | PORTS | STATUS | WORKDIR
agent-tools attach <ID>          # opencode TUI (--shell for plain bash)
agent-tools regenerate <ID>      # rewrite compose from current template + recreate
agent-tools reset <ID> [--wipe]  # rebuild container; --wipe drops volumes
agent-tools stop <ID>            # pause: container + volumes kept, zero CPU/RAM
agent-tools start <ID>           # resume a stopped instance (seconds)
agent-tools remove <ID> [--purge]    # destroy instance; --purge drops volumes
agent-tools ports                # port block map
agent-tools logs <ID>            # opencode serve log (works while stopped too)
agent-tools passwd               # shared opencode web password
agent-tools config [--sync-only] # edit shared config: validate + sync instances
agent-tools status [--json]      # instances + docker/serve state
agent-tools webui <ACTION>       # web panel: up|down|restart|build|reload|status
agent-tools publish <ID> <SLOT> [--ttl 48h|7d|30d|forever] [--slug NAME]
                                 # public capability URL /publish/<slug>/
                                 # for the service on port block slot SLOT
agent-tools publications [--json]    # published slugs + expiry state
agent-tools pub-extend <SLUG> [--ttl ...]  # renew / re-enable from now
agent-tools pub-rename <OLD> <NEW>   # change slug (old URL dies)
agent-tools unpublish <SLUG>     # drop a publication
```

## Web UI

`agent-tools webui up` runs one container (nginx + a small stdlib python API,
build from [`webui/Dockerfile`](webui/Dockerfile)) that turns **a single
port** into the whole console — no per-instance ports, subdomains or TLS
names needed (works with one plain HTTP tunnel):

```
http://HOST:8000/hub/          management dashboard (create/stop/start/reset/
                                regenerate/remove/logs, live state, typed
                                confirmations, file browser; zh/en + light/dark)
http://HOST:8000/               the OpenCode console: the app's own hub UI
http://HOST:8000/instances/ID/  instance ID as a server base (path-preserved)
http://HOST:8000/publish/SLUG/  public capability URL for one container port
```

With `AGENT_TOOLS_PROJECTS_ROOT` set, the panel's "New instance" form gets a
file browser bounded to that directory (symlink/path traversal are rejected,
and panel-created projects must live inside it). The directory is mounted
read-only into the webui container at `webui up` time.

Each row also gets a debug proxy: `http://HOST:8000/svc/<id>/<slot>/`
reverse-proxies instance free ports (`<id>`'s port block, slots
1..BLOCK-1) with the prefix stripped, WebSocket headers and redirect
rewriting (`Location:` headers pointing back at the proxy — absolute
path, loopback or entry host — are re-based under the prefix; targets
already carrying the prefix pass through unchanged, external redirects
pass through).
The panel dropdown lists only slots with a real listener — read from
`/proc/net/tcp` inside the instance container, since host-side probes
are fooled by docker-proxy accepting every published port — so it
doubles as a "which services are up" indicator.

### Public capability URLs (/publish/)

`publish <ID> <SLOT>` exposes ONE container port — the same port-block
slot the `/svc/` debug proxy uses — at `/publish/<slug>/`, with exactly
the `/svc/` proxying semantics (prefix stripped, redirect rewriting,
`X-Forwarded-Prefix`, WebSocket, no buffering). Meant for sharing: when
the entry sits behind an SSO edge (e.g. Authelia), the edge bypasses
`^/publish(/.*)?$` once, statically, and **the slug IS the credential**.
All publication state lives in the agent-tools registry; the edge never
changes per publication. The shared opencode password is NOT injected
toward published services — targets are arbitrary services, not opencode.

- default slug: 8 hex chars (32 bits); `--slug` / panel rename accept
  `[a-z0-9-]{1,64}` — renaming kills the old URL immediately
- TTL: 48h (default) / 7d / 30d / forever. Expiry only disables routing
  (the slug falls out of the nginx map → uniform 404); the registry row
  survives and can be re-enabled from the panel at any time. A backend
  reaper thread enforces expiry within ~30s, no panel traffic needed.
- panel: publish button next to the svc dropdown (publishes the selected
  port, with a warning + TTL dialog) and a published list at the bottom —
  copy link / extend / rename / unpublish
- slug-enumeration rate limiting belongs at the SSO edge (per real
  client IP, counting unknown-slug 404s too): webui-side limit_req
  cannot see those 404s (rewrite phase) and would only throttle
  legitimate traffic — so the webui deliberately has none
- removing an instance cascades its publications; `regenerate` keeps them

Anyone with the link reaches the service unauthenticated; whether that
is read-only depends on the service itself. `/hub/`, `/instances/` and
`/svc/` stay protected. An SSO edge bypassing this prefix should also
reject raw dot-segments (`..`, `%2e`) under it, so encoded traversal
cannot ride the bypass into protected locations after the proxy
normalizes the path, and rate-limit the prefix there (unknown-slug 404s
are emitted in nginx's rewrite phase, before webui-side limit_req runs).
The known `/svc/` limitation applies: prefix-stripped proxying cannot
cover services with hardcoded absolute paths.

### How the hub works

opencode's web app must own the origin root, so instances are NOT mounted
under URL prefixes. Instead the app's native multi-server model is used:
the entry root proxies a live instance pool (`upstream backend_pool` — the
first registered instance, the rest hot backups), and every project appears
as one of the app's own server connections under `/instances/<id>/` — a
base the SDK joins `api/...` onto, path preserved.

`webui/hubseed.js` (injected into the app HTML before the bundle) seeds
those connections before first paint, so no manual "Add server" is ever
needed. The panel backend serves it with the manifest inlined as
`var SERVERS = [...]` — the app itself makes no seeding request.
Seeding is idempotent, covers every
instance (the app's implicit local entry — the pool primary — is marked
`hidden` in the same store so the list reads as uniformly named instances),
and preserves user-added entries. The manifest carries ids/names only —
connection URLs are derived from the page origin in the browser, so the
same hub works unchanged from the LAN IP or a tunnel domain.
`render.py` regenerates nginx maps, the
pool and the manifest from the sqlite registry; `create` / `remove` /
`regenerate` and the publication commands hot-reload a running webui
automatically (`agent-tools webui reload` by hand also works).

The shared OpenCode web password is injected by nginx on every hop
(`Authorization` from the rendered config, mode 600); browsers never learn
it.

Notes:
- One console window already shows every project; extra browser tabs share
  the origin's HTTP/1.1 connection budget (~6 sockets/host — opencode holds
  one live event stream per connected server, so a second tab is usually
  fine, a third can start queueing). A TLS entry with HTTP/2 lifts the cap.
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
| `AGENT_TOOLS_WEBUI_PORT` | `8000` | webui entry port (panel + console) |
| `AGENT_TOOLS_WEBUI_BACKEND` | `8711` | panel API port (loopback only) |
| `AGENT_TOOLS_PROJECTS_ROOT` | *(unset)* | webui only: panel file-browser root, mounted read-only into the webui container; panel `create` stays inside it. The CLI never consults this (`create` takes any path) |

### Shared instance config

`$AGENT_TOOLS_HOME/config/*.jsonc` is mounted read-only into every instance
at `/opt/agent/config` and materialized into `~/.config/opencode/` at each
container start. To change it on running instances, use:

```
agent-tools config             # visudo-style: $EDITOR -> validate -> install -> sync
agent-tools config --sync-only # validate + push the current file, no editor
```

The edit happens on a temp copy; invalid JSONC never reaches the installed
file or the containers (re-edit prompt on failure). Sync writes each file
**in place** (`cat >`) inside every running instance: opencode's config
watcher pins the file inode, so replacing the file (rename, symlink,
single-file bind mount) silently kills hot reload — in-place writes are the
one form that reliably triggers it, and running serves apply the change
without a restart. Container-local files (`cli.json`, `skills/`) are untouched.

## Conventions

- Instance ID: `<dirname>-<4hex>`; container `dev-<ID>`;
  volumes `<ID>-conda`, `<ID>-db`.
- The project directory passed to `create` is mounted at
  `/workspace/<dirname>` (basename). `/workspace` itself is the
  container's own layer: the generated `AGENTS.md` contract lives there
  and never inside a project directory.
- `regenerate` re-renders an instance's compose file from the current
  template and recreates the container; ids, ports and volumes are kept.
- `stop` / `start` pause and resume an instance without recreating it:
  the container filesystem and volumes survive, CPU/RAM drop to zero,
  and the restart policy (`unless-stopped`) keeps it stopped across host
  reboots. The port block stays reserved; active publications keep their
  rows and simply show "no listener" until the instance is started again.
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
