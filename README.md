# Monitoring Stack

Stack monitoring ringan berbasis Podman, **configurable**: service baru cukup
menambah satu file target, tanpa mengubah config atau restart.

## Layanan

| Service         | Peran                                      |
|-----------------|--------------------------------------------|
| Prometheus      | Scrape metrics + evaluasi alert            |
| Loki            | Penyimpanan log                            |
| Grafana         | Dashboard & visualisasi                    |
| node-exporter   | Metrics host (CPU/RAM/disk/network)        |
| Alloy           | Kumpul journald → Loki                     |
| Alertmanager    | Routing alert → Telegram                   |
| demo-app        | Contoh service Go+Gin (RED metrics + log)  |

## Dokumentasi

- [docs/ONBOARDING.md](./docs/ONBOARDING.md) — kontrak & langkah menambah service baru.
- [docs/USAGE.md](./docs/USAGE.md) — cara pakai harian, dashboard, alert, log, troubleshooting.

## Quick start

```sh
podman-compose up -d
```

Grafana: http://localhost:3000 (`admin`/`admin`) → dashboard **Services Overview**.

## Struktur

```
docker-compose.yml          # definisi stack
prometheus.yml              # scrape (file_sd targets/*.json)
alerts.yml                  # alert generik (ServiceDown, RED)
targets/                    # *.json — daftar target per service (auto-reload)
grafana-provisioning/       # datasources + dashboards (provisioned)
  dashboards/provider.yaml
  dashboards/files/          # services-overview.json
  dashboards/files/Services/  # svc-<service>.json (dari make dashboards)
scripts/gen-dashboards.py    # generate dashboard per service
Makefile                     # up / down / dashboards / logs
docker-compose.prod.yml      # contoh compose untuk Docker (produksi)
alloy-config-docker.alloy    # Alloy untuk log container Docker
loki-config.yaml
alloy-config.alloy          # journald → Loki
alertmanager.yml            # rute + Telegram
demo-app/                   # contoh service Go+Gin
docs/                       # ONBOARDING.md, USAGE.md
```
