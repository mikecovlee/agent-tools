#!/usr/bin/env python3
"""Render webui/nginx.conf.tmpl into $AGENT_TOOLS_HOME/webui/nginx.conf.

Reads the agent-tools sqlite registry (instances + shared OpenCode web
password) and fills the template. The shared password becomes a Basic-auth
header that the proxy injects toward instances, so browser sessions never
carry it. Nothing sensitive is ever printed to stdout.

Used by `agent-tools webui`; also runnable directly for prototyping:

    python3 render.py [--port 8000] [--out <dir>]
"""

import argparse
import base64
import json
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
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
        try:
            pubs = con.execute(
                "SELECT slug, iid, slot, expires_at FROM publications"
            ).fetchall()
        except sqlite3.OperationalError:
            pubs = []  # registry predates the publications table
    finally:
        con.close()
    if not row:
        sys.exit("render: registry has no shared password")
    return inst, row[0], pubs


def main():
    ap = argparse.ArgumentParser(prog="agent-tools-webui-render")
    ap.add_argument("--port", default=os.environ.get("AGENT_TOOLS_WEBUI_PORT", "8000"))
    ap.add_argument("--backend", default=os.environ.get("AGENT_TOOLS_WEBUI_BACKEND", "8711"))
    ap.add_argument("--out", default=str(home() / "webui"))
    args = ap.parse_args()

    root = home()
    load_dotenv(root)
    inst, pw, pubs = registry(root)

    ident = re.compile(r"^[a-z0-9-]+$")
    for iid, _ in inst:
        if not ident.match(iid):
            sys.exit(f"render: refusing unsafe instance id in map: {iid!r}")
    mapping = " ".join(f'"{iid}" {pb};' for iid, pb in inst)
    # only ACTIVE publications route; expired slugs fall out of the map
    # (404) while their registry rows survive for re-enabling
    ports = dict(inst)
    now = datetime.now(timezone.utc)
    pubmap = []
    for slug, iid, slot, exp in pubs:
        if not ident.match(slug):
            sys.exit(f"render: refusing unsafe slug in map: {slug!r}")
        if iid not in ports:
            continue
        if exp is not None and datetime.fromisoformat(exp) <= now:
            continue
        pubmap.append(f'"{slug}" {ports[iid] + slot};')
    pubmap = " ".join(pubmap)
    block = int(os.environ.get("AGENT_TOOLS_BLOCK", "10"))
    svc = " ".join(
        f'"{iid}:{n}" {pb + n};'
        for iid, pb in inst for n in range(1, block)
    )
    pool = " ".join(
        f"server 127.0.0.1:{pb}{'' if i == 0 else ' backup'};"
        for i, (_, pb) in enumerate(inst)
    ) or "server 127.0.0.1:1;"
    auth = "Basic " + base64.b64encode(f"opencode:{pw}".encode()).decode()

    tmpl = (HERE / "nginx.conf.tmpl").read_text()
    conf = (
        tmpl.replace("__MAP__", mapping)
        .replace("__SVC_MAP__", svc)
        .replace("__PUB_MAP__", pubmap)
        .replace("__POOL__", pool)
        .replace("__AUTH__", auth)
        .replace("__PORT__", str(args.port))
        .replace("__BACKEND__", str(args.backend))
        .replace("__WEBROOT__", "/webui")
    )
    for ph in ("__MAP__", "__SVC_MAP__", "__PUB_MAP__", "__POOL__", "__AUTH__",
               "__PORT__", "__BACKEND__", "__WEBROOT__"):
        if ph in conf:
            sys.exit(f"render: placeholder {ph} not replaced")

    # Connection manifest consumed by webui/hubseed.js: ids and names only.
    # URLs are derived client-side from location.origin, so the hub works
    # unchanged from any entry point (LAN IP, tunnel domain, ...).
    servers = [{"iid": iid, "displayName": iid} for iid, _ in inst]

    out = Path(args.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o755)  # nginx workers must traverse it to serve hubseed/manifest
    (out / "instances").mkdir(exist_ok=True)
    (out / "instances" / "manifest.json").write_text(json.dumps({"servers": servers}))
    target = out / "nginx.conf"
    target.write_text(conf)
    os.chmod(target, 0o600)
    dash = HERE / "dashboard.html"
    if dash.exists():
        (out / "dashboard.html").write_text(dash.read_text())
    print(f"rendered {target.name} for {len(inst)} instance(s) on port {args.port}")


if __name__ == "__main__":
    main()
