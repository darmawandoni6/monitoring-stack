# Kontribusi: memantau service baru

Fire-and-forget. DevOps **tidak** perlu dipanggil. Setelah merge, dashboard muncul
sendiri di Grafana.

## 1. Service harus expose metric

`GET /metrics` dengan metric RED minimal:

```
http_requests_total{method,path,status}
http_request_duration_seconds_bucket{method,path,le}
```

Metric standar client library Prometheus (Go: `prometheus/client_golang`,
Python: `prometheus_client`) sudah sesuai. Kontrak lengkap:
[docs/ONBOARDING.md](./docs/ONBOARDING.md).

## 2. Tambah 1 file target

```sh
cp targets/.example.json.disabled targets/nama-service.json
$EDITOR targets/nama-service.json
```

```json
[
  {
    "targets": ["nama-service:8080"],
    "labels": { "service": "nama-service", "env": "prod", "team": "backend" }
  }
]
```

| Field | Wajib | Keterangan |
|---|---|---|
| `targets[0]` | ya | `host:port` yang bisa di-resolve dari container `prometheus` |
| `labels.service` | ya | jadi nama dashboard + label query |
| `labels.env` | tidak | `dev` (default), `staging`, `prod` |
| `labels.latency_tier` | tidak | `normal` (default), `fast`, `slow` — menentukan threshold alert latency |
| `labels.team` | tidak | ditampilkan di Services Overview |

## 3. Validasi lokal

```sh
python3 scripts/validate-targets.py
```

## 4. Buka Pull Request

```sh
git checkout -b add-target/nama-service
git add targets/nama-service.json
git commit -m "Add target: nama-service"
git push -u origin add-target/nama-service
gh pr create --fill
```

CI memvalidasi. **Jika hanya `targets/*.json` yang berubah, PR auto-merge.**
Perubahan lain (`prometheus.yml`, `alerts.yml`) butuh review DevOps.

## 5. Tunggu

| Waktu | yang terjadi |
|---|---|
| ≤2 menit | cron server `git pull` + `make dashboards` |
| +30 detik | Prometheus scrape target baru |
| +30 detik | Grafana memuat `Services/nama-service` |

Cek: Grafana → **Services Overview** → service muncul, `Up = 1`.

## Tidak perlu

- Edit `prometheus.yml` atau `alerts.yml`
- Restart Prometheus/Grafana
- Ubah `scripts/gen-dashboards.py`
- Ikut commit file dashboard hasil generate (dibuat server)

## Kalau `Up = 0`

Host tidak reachable dari container `prometheus`. Cek dari dalam container:

```sh
podman exec monitoring-stack_prometheus_1 wget -qO- http://nama-service:8080/metrics
```
