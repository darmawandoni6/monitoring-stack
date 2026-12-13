#!/usr/bin/env python3
"""Generate satu dashboard Grafana per service dari targets/*.json.

Dipakai setelah menambah/menghapus file di targets/. Jalankan: python3 scripts/gen-dashboards.py
Output: grafana-provisioning/dashboards/files/Services/svc-<service>.json
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGETS = ROOT / "targets"
OUT = ROOT / "grafana-provisioning" / "dashboards" / "files" / "Services"

DS_PROM = {"type": "prometheus", "uid": "${ds_prom}"}
DS_LOKI = {"type": "loki", "uid": "${ds_loki}"}


def targets():
    for f in sorted(TARGETS.glob("*.json")):
        for group in json.loads(f.read_text()):
            svc = group.get("labels", {}).get("service")
            if svc:
                yield svc


def panel(pid, kind, title, expr, pos, **kw):
    p = {
        "id": pid,
        "type": kind,
        "title": title,
        "datasource": kw.pop("ds", DS_PROM),
        "gridPos": pos,
        "targets": [{"refId": "A", "expr": expr}],
    }
    p.update(kw)
    return p


def dashboard(svc):
    sel = f'job="services",service="{svc}"'
    return {
        "uid": f"svc-{svc}",
        "title": svc,
        "tags": ["service", svc],
        "timezone": "browser",
        "editable": True,
        "schemaVersion": 39,
        "version": 1,
        "time": {"from": "now-1h", "to": "now"},
        "refresh": "30s",
        "templating": {
            "list": [
                {"name": "ds_prom", "label": "Prometheus", "type": "datasource", "query": "prometheus", "current": {}, "hide": 0},
                {"name": "ds_loki", "label": "Loki", "type": "datasource", "query": "loki", "current": {}, "hide": 0},
            ]
        },
        "panels": [
            # Baris 1: kondisi penting — latar berwarna agar terlihat dari jauh.
            panel(1, "stat", "Up", f"up{{{sel}}}", {"h": 4, "w": 4, "x": 0, "y": 0},
                  options={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"thresholds": {"mode": "absolute", "steps": [
                      {"color": "red", "value": None}, {"color": "green", "value": 1}]}}, "overrides": []}),
            panel(3, "stat", "Error Rate 5xx (%)",
                  f'100 * (sum(rate(http_requests_total{{{sel},status=~"5.."}}[$__rate_interval])) or vector(0))'
                  f" / (sum(rate(http_requests_total{{{sel}}}[$__rate_interval])) or vector(0))",
                  {"h": 4, "w": 4, "x": 4, "y": 0},
                  options={"colorMode": "background", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "percent", "decimals": 2, "thresholds": {"mode": "absolute", "steps": [
                      {"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 5}]}},
                      "overrides": []}),
            panel(4, "stat", "Latency p95 (ms)",
                  f"1000 * histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{{{sel}}}[$__rate_interval])))",
                  {"h": 4, "w": 4, "x": 8, "y": 0},
                  options={"colorMode": "background", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "ms", "decimals": 1, "thresholds": {"mode": "absolute", "steps": [
                      {"color": "green", "value": None}, {"color": "orange", "value": 250}, {"color": "red", "value": 500}]}},
                      "overrides": []}),
            panel(9, "stat", "In-Flight",
                  f"sum(http_requests_in_flight{{{sel}}})",
                  {"h": 4, "w": 4, "x": 12, "y": 0},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "short"}, "overrides": []}),
            panel(2, "stat", "Request Rate (req/s)", f"sum(rate(http_requests_total{{{sel}}}[$__rate_interval]))",
                  {"h": 4, "w": 4, "x": 16, "y": 0},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "reqps", "decimals": 2}, "overrides": []}),
            panel(11, "stat", "Memory RSS",
                  f"process_resident_memory_bytes{{{sel}}} / 1024 / 1024",
                  {"h": 4, "w": 4, "x": 20, "y": 0},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "decmbytes", "decimals": 1}, "overrides": []}),
            # Baris 2: penyebab error & bukti log.
            panel(7, "timeseries", "Error Rate 5xx by Path",
                  f'sum by (path) (rate(http_requests_total{{{sel},status=~"5.."}}[$__rate_interval]))',
                  {"h": 8, "w": 12, "x": 0, "y": 4},
                  targets=[{"refId": "A", "expr": f'sum by (path) (rate(http_requests_total{{{sel},status=~"5.."}}[$__rate_interval]))', "legendFormat": "{{path}}"}],
                  fieldConfig={"defaults": {"unit": "reqps", "custom": {"drawStyle": "bars", "fillOpacity": 30}}, "overrides": []}),
            panel(10, "logs", "Live Log",
                  f'{{service="{svc}"}}',
                  {"h": 8, "w": 12, "x": 12, "y": 4}, ds=DS_LOKI,
                  options={"showTime": True, "sortOrder": "Descending", "wrapLogMessage": True}),
            # Baris 3: diagnosis trafik & latency per path.
            panel(5, "timeseries", "Request Rate by Path",
                  f"sum by (path) (rate(http_requests_total{{{sel}}}[$__rate_interval]))",
                  {"h": 8, "w": 12, "x": 0, "y": 12},
                  targets=[{"refId": "A", "expr": f"sum by (path) (rate(http_requests_total{{{sel}}}[$__rate_interval]))", "legendFormat": "{{path}}"}],
                  fieldConfig={"defaults": {"unit": "reqps", "custom": {"drawStyle": "line", "fillOpacity": 10}}, "overrides": []}),
            panel(6, "timeseries", "Latency p95 per Path (ms)",
                  f"1000 * histogram_quantile(0.95, sum by (le, path) (rate(http_request_duration_seconds_bucket{{{sel}}}[$__rate_interval])))",
                  {"h": 8, "w": 12, "x": 12, "y": 12},
                  targets=[{"refId": "A", "expr": f"1000 * histogram_quantile(0.95, sum by (le, path) (rate(http_request_duration_seconds_bucket{{{sel}}}[$__rate_interval])))", "legendFormat": "{{path}}"}],
                  fieldConfig={"defaults": {"unit": "ms", "custom": {"drawStyle": "line", "fillOpacity": 10}}, "overrides": []}),
            # Baris 4: komposisi status kode.
            panel(8, "timeseries", "Status Code Breakdown",
                  f"sum by (status) (rate(http_requests_total{{{sel}}}[$__rate_interval]))",
                  {"h": 8, "w": 24, "x": 0, "y": 20},
                  targets=[{"refId": "A", "expr": f"sum by (status) (rate(http_requests_total{{{sel}}}[$__rate_interval]))", "legendFormat": "{{status}}"}],
                  fieldConfig={"defaults": {"unit": "reqps", "custom": {"drawStyle": "line", "fillOpacity": 20, "stacking": {"mode": "normal"}}}, "overrides": []}),
            # Baris 5: resource proses aplikasi (metric bawaan client library,
            # bukan container). Jalan sama di Podman maupun Docker.
            panel(12, "stat", "CPU Usage (%)",
                  f"rate(process_cpu_seconds_total{{{sel}}}[$__rate_interval]) * 100",
                  {"h": 4, "w": 8, "x": 0, "y": 28},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "percent", "decimals": 2, "thresholds": {"mode": "absolute", "steps": [
                      {"color": "green", "value": None}, {"color": "orange", "value": 70}, {"color": "red", "value": 90}]}},
                      "overrides": []}),
            panel(13, "stat", "Goroutines",
                  f"go_goroutines{{{sel}}}",
                  {"h": 4, "w": 8, "x": 8, "y": 28},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "short"}, "overrides": []}),
            panel(14, "stat", "Open FDs",
                  f"process_open_fds{{{sel}}}",
                  {"h": 4, "w": 8, "x": 16, "y": 28},
                  options={"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "short"}, "overrides": []}),
            # Baris 6: jumlah error dari log Loki, bukan metrik. Counter
            # http_requests_total reset tiap redeploy, jadi tak bisa dipakai
            # menghitung "error hari ini". Log tak reset. `$__range` mengikuti
            # time picker (hari ini, 30 hari, rentang custom, ...).
            panel(15, "stat", "Error 5xx (range terpilih)",
                  f'sum(count_over_time({{service="{svc}"}} | json | level="error" [$__range]))',
                  {"h": 4, "w": 8, "x": 0, "y": 32}, ds=DS_LOKI,
                  options={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "short", "decimals": 0, "noValue": "0", "thresholds": {"mode": "absolute", "steps": [
                      {"color": "green", "value": None}, {"color": "orange", "value": 1}, {"color": "red", "value": 100}]}},
                      "overrides": []}),
            panel(16, "stat", "Gagal request 4xx (range terpilih)",
                  f'sum(count_over_time({{service="{svc}"}} | json | level="warn" [$__range]))',
                  {"h": 4, "w": 8, "x": 8, "y": 32}, ds=DS_LOKI,
                  options={"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}},
                  fieldConfig={"defaults": {"unit": "short", "decimals": 0, "noValue": "0", "thresholds": {"mode": "absolute", "steps": [
                      {"color": "green", "value": None}, {"color": "orange", "value": 1}]}},
                      "overrides": []}),
            panel(17, "timeseries", "Error 5xx per Path (dari log)",
                  f'sum by (path) (count_over_time({{service="{svc}"}} | json | level="error" [$__interval]))',
                  {"h": 4, "w": 8, "x": 16, "y": 32}, ds=DS_LOKI,
                  targets=[{"refId": "A", "expr": f'sum by (path) (count_over_time({{service="{svc}"}} | json | level="error" [$__interval]))', "legendFormat": "{{path}}"}],
                  fieldConfig={"defaults": {"unit": "short", "custom": {"drawStyle": "bars", "fillOpacity": 30, "stacking": {"mode": "normal"}}, "noValue": "0"}, "overrides": []}),
        ],
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("svc-*.json"):
        old.unlink()
    seen = set()
    for svc in targets():
        if svc in seen:
            continue
        seen.add(svc)
        (OUT / f"svc-{svc}.json").write_text(json.dumps(dashboard(svc), indent=2))
        print(f"generated svc-{svc}.json")
    if not seen:
        print("no targets found", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
