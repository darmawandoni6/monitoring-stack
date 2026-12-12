# Onboarding Service Baru ke Monitoring

Monitoring ini **configurable**: menambah service baru **tidak** perlu mengubah `prometheus.yml`, `alerts.yml`, atau restart Prometheus.

## Kontrak yang harus dipenuhi service

1. **Expose endpoint metrics** di `GET /metrics` (Prometheus client library).
   - Gunakan nama metric standar RED:
     - `http_requests_total{method,path,status}` (counter)
     - `http_request_duration_seconds` (histogram)
     - `http_requests_in_flight` (gauge, opsional — panel In-Flight; fallback `go_goroutines`)
   - Metric proses otomatis dari client library, dipakai panel Resource dashboard:
     `process_resident_memory_bytes`, `process_cpu_seconds_total`,
     `process_open_fds`, `go_goroutines`. Tidak perlu ditulis manual.
   - Lihat contoh di `demo-app/main.go`.
2. **Health endpoint** `GET /healthz` (opsional tapi disarankan).
3. **Jalan di network Podman `monitoring-stack_monitoring`** dan bisa di-resolve DNS
   dengan nama host yang stabil (contoh: `demo-app:8080`).
4. **Log ke stdout** — otomatis masuk journald → Alloy → Loki.

## Langkah onboarding (1 file)

1. Tambah file `targets/<service>.json`:

   ```json
   [
     {
       "targets": ["<host>:<port>"],
       "labels": {
         "service": "<nama-service>",
         "env": "dev",
         "team": "<tim>"
       }
     }
   ]
   ```

2. Simpan. Prometheus membaca ulang `targets/*.json` tiap 30 detik — **tanpa restart**.
3. Generate dashboard per service untuk service baru (sekali per perubahan target):

   ```sh
   make dashboards      # = python3 scripts/gen-dashboards.py
   ```

   Output: `grafana-provisioning/dashboards/files/Services/svc-<service>.json`.
   Grafana memuat otomatis ≤30 detik (tanpa restart).
4. Verifikasi: Prometheus → Status → Targets, job `services`, label `service=<nama-service>`.
5. Dashboard **Services Overview** memuat service di dropdown `$service`, dan dashboard
   **`<nama-service>`** (folder `Services`) tersedia terpisah.

## Label

| Label          | Wajib | Keterangan                                          |
|----------------|-------|-----------------------------------------------------|
| `service`      | ya    | Nama service (dipakai dashboard & alert)            |
| `env`          | ya*   | `dev` / `staging` / `prod` (default `dev` bila kosong) |
| `latency_tier` | tidak | `fast` (<0.2s) / `normal` (default, <0.5s) / `slow` (<2s) — threshold alert p95 |
| `team`         | tidak | Nama tim pemilik                                   |

\* `env` diisi otomatis `dev` oleh Prometheus jika tidak diset.

## Alert otomatis (generik, berlaku semua service)

| Alert                                 | Kondisi                                  |
|---------------------------------------|------------------------------------------|
| `ServiceDown`                         | `up{job="services"} == 0` selama 1m      |
| `ServiceHighErrorRate`                | rasio 5xx > 5% selama 5m                 |
| `ServiceHighErrorRateCritical`        | rasio 5xx > 25% selama 5m                |
| `ServiceHighLatencyP95Fast/Normal/Slow` | p95 melewati threshold tier (0.2/0.5/2s) |
| `ServiceErrorBudgetBurnFast/Medium/Slow` | SLO availability 99.5% terbakar terlalu cepat |

Tidak perlu menambah rule per service, selama metric RED standar dipakai.

## Menghapus service

Hapus file `targets/<service>.json`. Prometheus berhenti scrape dalam ≤30 detik.

## Troubleshooting

- `up == 0` → cek service hidup & host:port benar di network `monitoring`.
- Tidak muncul di dropdown → cek label `service` terisi di `targets/*.json`.
- Tanpa metric RED → panel rate/error/latency kosong, `up` tetap ada.
