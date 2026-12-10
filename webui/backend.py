#!/usr/bin/env python3
"""agent-tools webui management API (loopback only; nginx exposes it under
/hub/api/). Reads state via `agent-tools status --json`, performs
management actions by calling the agent-tools CLI itself, then regenerates
the nginx instance map and hot-reloads nginx. Serves /hubseed.js with the
instance manifest inlined (the app boots pre-seeded without a request of
its own) and an optional directory browser bounded by
AGENT_TOOLS_PROJECTS_ROOT. Never returns the OpenCode web password.
Stdlib only.
"""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

ALLOWED = {"create", "reset", "regenerate", "remove", "logs", "ports",
           "stop", "start",
           "publish", "unpublish", "pub-extend", "pub-rename"}
TTLS = ("48h", "7d", "30d", "forever")

HOME = os.environ.get("AGENT_TOOLS_HOME", os.path.expanduser("~/agent-tools"))
HERE = os.path.dirname(os.path.abspath(__file__))
BIN = os.environ.get("AGENT_TOOLS_BIN", "agent-tools")
RENDER = os.environ.get(
    "AGENT_TOOLS_RENDER", os.path.join(os.path.dirname(__file__), "render.py")
)
WEBUI = os.environ.get("AGENT_TOOLS_WEBUI_DIR", os.path.join(HOME, "webui"))
NGINX = os.environ.get("AGENT_TOOLS_NGINX", "nginx")
PORT = int(os.environ.get("AGENT_TOOLS_WEBUI_BACKEND", "8711"))
# Optional browse/creation boundary for the panel (webui only; the local
# CLI never consults this). Empty = no browsing, unrestricted paths.
PROJECTS_ROOT = os.environ.get("AGENT_TOOLS_PROJECTS_ROOT", "").strip()
BLOCK = int(os.environ.get("AGENT_TOOLS_BLOCK", "10"))


def _container_listening(iid):
    """Ports in LISTEN state inside the instance container.

    Host-side probes are useless here: compose publishes the whole port
    block, so docker-proxy accepts TCP on every published port even when
    nothing listens inside the container."""
    r = subprocess.run(
        ["docker", "exec", "dev-" + iid, "cat", "/proc/net/tcp", "/proc/net/tcp6"],
        capture_output=True, text=True, timeout=10)
    ports = set()
    if r.returncode != 0:
        return ports
    for line in r.stdout.splitlines():
        f = line.split()
        if len(f) >= 4 and f[3] == "0A":  # LISTEN
            ports.add(int(f[1].rsplit(":", 1)[1], 16))
    return ports


def slots_used(iid, port_base):
    """Free-slot numbers (1..BLOCK-1) with a real listener in the container —
    the same reachability the /svc proxy has."""
    ports = _container_listening(iid)
    return [n for n in range(1, BLOCK) if port_base + n in ports]


def inside_projects_root(path):
    """True when realpath(path) stays inside PROJECTS_ROOT (symlinks included)."""
    if not PROJECTS_ROOT:
        return True
    try:
        root = os.path.realpath(PROJECTS_ROOT)
        return os.path.commonpath([root, os.path.realpath(path)]) == root
    except (ValueError, OSError):
        return False


def run(cmd, timeout=240):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + ("\n" + p.stderr if p.stderr else "")).strip()
    except Exception as e:
        return 125, f"{type(e).__name__}: {e}"


_refresh_lock = threading.Lock()


def refresh():
    # serialize render+reload: panel actions and the expiry reaper can
    # otherwise interleave a half-written config with a reload
    with _refresh_lock:
        rc, out = run([sys.executable, RENDER, "--out", WEBUI], timeout=30)
        if rc != 0:
            return rc, "render: " + out
        return run([NGINX, "-c", os.path.join(WEBUI, "nginx.conf"), "-s", "reload"],
                   timeout=30)


def audit(op, target, rc, note=""):
    """One stderr line per management action (visible via docker logs)."""
    sys.stderr.write("%s action op=%s target=%s rc=%s%s\n" % (
        time.strftime("%Y-%m-%dT%H:%M:%S"), op, target, rc, note))
    sys.stderr.flush()


def do_action(body):
    op = body.get("op")
    if op not in ALLOWED:
        return 400, {"error": f"op '{op}' not allowed"}
    iid = str(body.get("id") or "").strip()
    slug = str(body.get("slug") or "").strip()
    argv = [sys.executable, BIN]
    if op == "create":
        path = str(body.get("path") or "").strip()
        if not path.startswith("/"):
            return 400, {"error": "create needs an absolute project path"}
        if PROJECTS_ROOT:
            if not inside_projects_root(path):
                return 400, {"error": f"path must be inside {PROJECTS_ROOT}"}
            if not os.path.isdir(path):
                return 400, {"error": "directory must already exist "
                                      "(the panel's projects root is read-only)"}
        argv += ["create", path]
    elif op in ("reset", "remove"):
        if not iid:
            return 400, {"error": "id required"}
        if body.get("confirm") != iid:
            return 400, {"error": f"confirm must be typed exactly: {iid}"}
        argv += [op, iid]
        if op == "reset" and body.get("wipe"):
            argv.append("--wipe")
        if op == "remove" and body.get("purge"):
            argv.append("--purge")
    elif op in ("regenerate", "logs", "stop", "start"):
        if not iid:
            return 400, {"error": "id required"}
        argv += [op, iid]
    elif op == "ports":
        argv += ["ports"]
    elif op == "publish":
        if not iid:
            return 400, {"error": "id required"}
        try:
            slot = int(body.get("slot"))
        except (TypeError, ValueError):
            return 400, {"error": "slot required (port block offset)"}
        if not 1 <= slot < BLOCK:
            return 400, {"error": f"slot must be 1..{BLOCK - 1}"}
        ttl = str(body.get("ttl") or "48h")
        if ttl not in TTLS:
            return 400, {"error": "ttl must be one of " + "|".join(TTLS)}
        argv += ["publish", iid, str(slot), "--ttl", ttl]
    elif op in ("unpublish", "pub-extend", "pub-rename"):
        if not slug:
            return 400, {"error": "slug required"}
        if op == "unpublish":
            argv += ["unpublish", slug]
        elif op == "pub-extend":
            ttl = str(body.get("ttl") or "48h")
            if ttl not in TTLS:
                return 400, {"error": "ttl must be one of " + "|".join(TTLS)}
            argv += ["pub-extend", slug, "--ttl", ttl]
        else:
            new = str(body.get("new") or "").strip()
            if not new:
                return 400, {"error": "new slug required"}
            argv += ["pub-rename", slug, new]
    rc, out = run(argv)
    note = (" wipe=1" if op == "reset" and body.get("wipe") else
            " purge=1" if op == "remove" and body.get("purge") else "")
    audit(op, iid or slug or str(body.get("path") or "-"), rc, note)
    # stop/start change docker state only — the nginx instance map is
    # registry-driven, so no render+reload (and no SSE cut) is needed
    if rc == 0 and op not in ("logs", "ports", "stop", "start"):
        rrc, rout = refresh()
        if rrc != 0:
            out += "\nwebui reload: " + rout
    return (200 if rc == 0 else 500), {"ok": rc == 0, "output": out[-4000:]}


def hubseed_js():
    """hubseed.js with the manifest inlined as `var SERVERS = [...]`."""
    try:
        with open(os.path.join(WEBUI, "instances", "manifest.json")) as f:
            servers = json.load(f).get("servers", [])
    except Exception:
        servers = []
    try:
        with open(os.path.join(HERE, "hubseed.js")) as f:
            src = f.read()
    except Exception:
        src = ""
    return "var SERVERS = " + json.dumps(servers) + ";\n" + src


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/hubseed.js":
            data = hubseed_js().encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/hub/api/browse":
            if not PROJECTS_ROOT:
                return self._send(400, {"error": "AGENT_TOOLS_PROJECTS_ROOT not configured"})
            root = os.path.realpath(PROJECTS_ROOT)
            rel = parse_qs(urlparse(self.path).query).get("path", [""])[0]
            target = os.path.realpath(os.path.join(root, rel.lstrip("/")))
            try:
                ok = os.path.commonpath([root, target]) == root
            except ValueError:
                ok = False
            if not ok or not os.path.isdir(target):
                return self._send(400, {"error": "path outside projects root"})
            try:
                dirs = sorted(d for d in os.listdir(target)
                              if not d.startswith(".")
                              and os.path.isdir(os.path.join(target, d)))
            except OSError as e:
                return self._send(400, {"error": f"cannot list directory: {e}"})
            return self._send(200, {"root": PROJECTS_ROOT, "path": rel, "dirs": dirs})
        if path == "/hub/api/state":
            rc, out = run([sys.executable, BIN, "status", "--json"], timeout=60)
            if rc != 0:
                return self._send(500, {"error": out})
            try:
                data = json.loads(out)
            except Exception:
                return self._send(500, {"error": "bad status json"})
            data["projects_root"] = PROJECTS_ROOT
            for inst in data.get("instances", []):
                inst["slots_used"] = slots_used(inst["id"], inst["port_base"])
            return self._send(200, data)
        self._send(404, {"error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/hub/api/action":
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._send(400, {"error": "bad content-length"})
        if n > 1_000_000:
            # body is not drained — must not keep the connection alive
            self.close_connection = True
            return self._send(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self._send(400, {"error": "bad json"})
        code, payload = do_action(body)
        self._send(code, payload)

    def log_message(self, *_):
        pass


def _expiry_reaper():
    """Enforce publication expiry without panel traffic: render+reload
    ONLY on true expiry transitions (a row that still exists but turned
    inactive). Publish/unpublish/rename already refresh via their action
    or CLI hook — reloading again here would cut SSE twice and mislabel
    the audit trail."""
    last = None  # slug -> active at previous tick
    while True:
        time.sleep(30)
        rc, out = run([sys.executable, BIN, "publications", "--json"], timeout=30)
        if rc != 0:
            continue
        try:
            cur = {p["slug"]: p["active"] for p in json.loads(out)}
        except Exception:
            continue
        if last is not None:
            expired = sorted(s for s, a in cur.items() if last.get(s) and not a)
            if expired:
                rrc, rout = refresh()
                audit("expire", ",".join(expired), rrc,
                      "" if rrc == 0 else " " + rout[-200:])
        last = cur


if __name__ == "__main__":
    threading.Thread(target=_expiry_reaper, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
