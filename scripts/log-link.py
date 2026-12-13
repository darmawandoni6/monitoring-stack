#!/usr/bin/env python3
"""Buat URL Grafana Explore ke log terfilter, untuk annotation `pagelink`.

Alert Grafana-managed tak bisa query Loki saat mengirim notifikasi, jadi pesan
Telegram hanya membawa link. Script ini menyusun link itu tanpa salah encode.

Contoh:
    python3 scripts/log-link.py --service demo-app --path /payments/:id --level error
    python3 scripts/log-link.py --service demo-app --path /payments/:id --level warn --status 400

Tempel output apa adanya ke annotation `pagelink` pada alert rule, lalu tambah
label `endpoint_alert=true` agar route Telegram di
grafana-provisioning/alerting/policies.yaml cocok.
"""
import argparse
import base64
import json
import sys
import urllib.error
import urllib.parse
import urllib.request


def loki_uid(grafana: str, user: str, password: str) -> str:
    """Ambil UID datasource Loki dari API Grafana (bukan hardcode)."""
    req = urllib.request.Request(
        f"{grafana.rstrip('/')}/api/datasources",
        headers={"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            sources = json.load(resp)
    except (urllib.error.URLError, urllib.error.HTTPError) as e:
        raise SystemExit(f"gagal baca datasource dari {grafana}: {e}")

    for ds in sources:
        if ds.get("type") == "loki":
            return ds["uid"]
    raise SystemExit("datasource Loki tidak ditemukan di Grafana")


def build_logql(service: str, path: str, level: str, status: str | None) -> str:
    logql = f'{{service="{service}"}} | json | level="{level}" | path="{path}"'
    if status:
        logql += f" | status={status}"
    return logql


def main() -> int:
    p = argparse.ArgumentParser(description="Buat URL Explore Grafana ke log terfilter.")
    p.add_argument("--service", required=True, help='label Loki service, mis. "demo-app"')
    p.add_argument("--path", required=True, help='path log, mis. "/payments/:id" (harus literal)')
    p.add_argument("--level", default="error", help='level log: error untuk 5xx, warn untuk 4xx (default error)')
    p.add_argument("--status", help="kode status persis, mis. 400 (opsional)")
    p.add_argument("--from", dest="from_", default="now-2h", help="awal rentang waktu (default now-2h)")
    p.add_argument("--to", default="now", help="akhir rentang waktu (default now)")
    p.add_argument("--grafana", default="http://localhost:3000", help="URL Grafana")
    p.add_argument("--user", default="admin", help="user Grafana")
    p.add_argument("--password", default="admin", help="password Grafana")
    args = p.parse_args()

    uid = loki_uid(args.grafana, args.user, args.password)
    logql = build_logql(args.service, args.path, args.level, args.status)
    panes = json.dumps({"a": {
        "datasource": uid,
        "queries": [{"refId": "A", "datasource": {"uid": uid, "type": "loki"}, "expr": logql}],
        "range": {"from": args.from_, "to": args.to},
    }}, separators=(",", ":"))

    base = f"{args.grafana.rstrip('/')}/explore"
    print(f"{base}?schemaVersion=1&orgId=1&panes={urllib.parse.quote(panes, safe='')}")
    print(file=sys.stderr)
    print(f"LogQL: {logql}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
