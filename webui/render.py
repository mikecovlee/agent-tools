#!/usr/bin/env python3
"""Render webui/nginx.conf.tmpl into $AGENT_TOOLS_HOME/webui/nginx.conf.

Reads the agent-tools sqlite registry (instances + shared OpenCode web
password) and fills the template. The shared password becomes a Basic-auth
header that the proxy injects toward instances, so browser sessions never
carry it. Nothing sensitive is ever printed to stdout.

Used by `agent-tools webui`; also runnable directly for prototyping:

    python3 render.py [--port 8700] [--out <dir>]
"""

import argparse
import base64
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent


def home():
    return Path(os.environ.get("AGENT_TOOLS_HOME") or (Path.home() / "agent-tools"))


def load_dotenv(root):
    f = root / ".env"
    if not f.exists():
        return
    for line in f.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


def registry(root):
    db = root / "agent-tools.db"
    if not db.exists():
        sys.exit(f"render: no registry at {db} (run agent-tools create first)")
    con = sqlite3.connect(db, timeout=15)
    try:
        inst = con.execute(
            "SELECT id, port_base FROM instances ORDER BY port_base"
        ).fetchall()
        row = con.execute(
            "SELECT value FROM settings WHERE key='opencode_password'"
        ).fetchone()
    finally:
        con.close()
    if not row:
        sys.exit("render: registry has no shared password")
    return inst, row[0]


def main():
    ap = argparse.ArgumentParser(prog="agent-tools-webui-render")
    ap.add_argument("--port", default=os.environ.get("AGENT_TOOLS_WEBUI_PORT", "8700"))
    ap.add_argument("--backend", default=os.environ.get("AGENT_TOOLS_WEBUI_BACKEND", "8711"))
    ap.add_argument("--host", default="", help="host used in /instances manifest URLs")
    ap.add_argument("--out", default=str(home() / "webui"))
    args = ap.parse_args()

    root = home()
    load_dotenv(root)
    inst, pw = registry(root)

    ident = re.compile(r"^[a-z0-9-]+$")
    for iid, _ in inst:
        if not ident.match(iid):
            sys.exit(f"render: refusing unsafe instance id in map: {iid!r}")
    mapping = " ".join(f'"{iid}" {pb};' for iid, pb in inst)
    pool = " ".join(
        f"server 127.0.0.1:{pb}{'' if i == 0 else ' backup'};"
        for i, (_, pb) in enumerate(inst)
    ) or "server 127.0.0.1:1;"
    auth = "Basic " + base64.b64encode(f"opencode:{pw}".encode()).decode()

    tmpl = (HERE / "nginx.conf.tmpl").read_text()
    conf = (
        tmpl.replace("__MAP__", mapping)
        .replace("__POOL__", pool)
        .replace("__AUTH__", auth)
        .replace("__PORT__", str(args.port))
        .replace("__BACKEND__", str(args.backend))
        .replace("__WEBROOT__", "/webui")
    )
    for ph in ("__MAP__", "__POOL__", "__AUTH__", "__PORT__", "__BACKEND__", "__WEBROOT__"):
        if ph in conf:
            sys.exit(f"render: placeholder {ph} not replaced")

    # connection manifest consumed by webui/hubseed.js: every instance as an
    # http server base reachable through the SAME single entry point.
    host = os.environ.get("AGENT_TOOLS_HOST") or args.host or ""
    if not host:
        r = subprocess.run(["hostname", "-I"], capture_output=True, text=True)
        host = r.stdout.split()[0] if r.stdout.split() else "127.0.0.1"
    servers = [{"iid": iid, "displayName": iid, "local": i == 0,
                "url": f"http://{host}:{args.port}/instances/{iid}/"}
               for i, (iid, _) in enumerate(inst)]
    import json as _json

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o755)  # nginx workers must traverse it to serve the shims
    (out / "instances").mkdir(exist_ok=True)
    (out / "instances" / "manifest.json").write_text(_json.dumps({"servers": servers}))
    target = out / "nginx.conf"
    target.write_text(conf)
    os.chmod(target, 0o600)
    dash = HERE / "dashboard.html"
    if dash.exists():
        (out / "dashboard.html").write_text(dash.read_text())
    for name in ("hubseed.js",):
        src = HERE / name
        if src.exists():
            (out / name).write_text(src.read_text())
    print(f"rendered {target.name} for {len(inst)} instance(s) on port {args.port}")


if __name__ == "__main__":
    main()
