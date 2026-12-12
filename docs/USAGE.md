# Cara Pakai Monitoring Stack

Panduan operasional harian. Untuk kontrak onboarding service baru, lihat
[ONBOARDING.md](./ONBOARDING.md).

## 1. Nyalakan / matikan stack

```sh
cd /home/doni/me/monitoring-stack
podman-compose up -d        # nyalakan
podman-compose ps           # cek status
podman-compose down         # matikan (volume tetap)
```

Akses:

| Layanan      | URL                     | Catatan            |
|--------------|-------------------------|--------------------|
| Grafana      | http://localhost:3000   | login `admin`/`admin` |
| Prometheus   | http://localhost:9090   |                    |
| Alertmanager | http://localhost:9093   |                    |
| Loki         | http://localhost:3100   | API                |
| demo-app     | http://localhost:8080   | contoh service     |

## 2. Lihat dashboard

Grafana → **Dashboards**:

- **Services Overview** — tabel ringkas semua service (Service, Env, Up, Rate, Error 5xx %, p95).
  - Dropdown **Env** untuk filter. Klik nilai kolom **Service** untuk drill-down.
  - Panel tambahan: Request rate & Latency p95 per service (grafik).
- **Folder `Services`** — satu dashboard per service (mis. `demo-app`), dibuat oleh
  `make dashboards`. Layout 5 baris:
  1. **Stat**: Up | Request Rate | Error Rate 5xx % | Latency p95
  2. **Traffic & Latency**: Request Rate by Path | Latency p95 per Path
  3. **Errors**: Error Rate 5xx by Path | Status Code Breakdown
  4. **Runtime & Log**: In-Flight Requests (+ goroutines) | Live Log (Loki)
  5. **Resource** (proses app, bukan container): Memory RSS | CPU % | Goroutines | Open FDs
- **Node Exporter Full** — CPU/RAM/disk host.
- **Prometheus Self-Monitoring** — health Prometheus.

Catatan panel error:
- `Error Rate 5xx (%)` pakai `or vector(0)` → tampil **0** saat tak ada error (bukan No data).
- `Error Rate 5xx by Path` kosong saat tak ada error 5xx itu **normal** (series baru ada saat error terjadi).

Catatan panel Resource:
- Sumbernya metric **proses aplikasi** (`process_resident_memory_bytes`,
  `process_cpu_seconds_total`, `go_goroutines`, `process_open_fds`) — bawaan
  client library Go. Sama persis di Podman maupun Docker.
- Bukan metric container. CPU/RAM container butuh cAdvisor (hanya di Docker host);
  rootless Podman tidak mengeksposnya.
- Untuk bahasa lain, sesuaikan nama metric (mis. Python: `process_*` juga tersedia).

## 3. Onboard service baru

Ringkas (detail: [ONBOARDING.md](./ONBOARDING.md)):

1. Service expose `GET /metrics` dengan metric RED:
   `http_requests_total`, `http_request_duration_seconds`.
2. Service di network `monitoring-stack_monitoring`.
3. Buat file `targets/<nama>.json`:

```json
[
  {
    "targets": ["nama-service:8080"],
    "labels": { "service": "nama-service", "env": "prod", "team": "backend" }
  }
]
```

4. Selesai. Prometheus membaca ulang **≤30 detik**, service muncul di dashboard
   `Services Overview`. Tidak perlu edit `prometheus.yml` atau restart.

**Dashboard per service**

Setelah menambah target, buat dashboard khusus untuk service itu:

```sh
make dashboards      # = python3 scripts/gen-dashboards.py
```

Script membaca `targets/*.json` dan menulis `grafana-provisioning/dashboards/files/Services/svc-<service>.json`.
Grafana memuat otomatis ≤30 detik. Dashboard muncul di folder `Services` dengan nama service.

## 4. Cek target & alert Prometheus

- Target: http://localhost:9090/targets → job `services`
- Rules: http://localhost:9090/rules
- Alert aktif: http://localhost:9090/alerts

## 5. Uji alert (demo)

```sh
for i in $(seq 1 50); do curl -s -o /dev/null localhost:8080/boom; done
```

Tunggu 5 menit → `ServiceHighErrorRate` pending → firing → Alertmanager kirim
Telegram. Lihat di http://localhost:9093.

## 6. Lihat log

**Aturan log:** yang masuk Loki **hanya** `error`, `warn`, dan `slow`
(request >1 detik walau status 200). `/healthz` dan `/metrics` tidak pernah
dilog. Endpoint berjalan normal (`info`) juga dibuang agar storage hemat.

Grafana → **Explore** → datasource **Loki**:

```
{service="demo-app"}
```

Semua log error:

```
{service="demo-app"} | json | level="error"
```

Request lambat (>1 detik):

```
{service="demo-app"} | json | level="slow"
```

## 7. Tambah alert baru

Edit `alerts.yml`, lalu reload Prometheus:

```sh
podman exec monitoring-stack_prometheus_1 kill -HUP 1
# atau
podman-compose up -d --force-recreate prometheus
```

Verifikasi: `curl -s localhost:9090/api/v1/rules` → semua `health=ok`.

## 7b. Kredensial Telegram (secrets)

Token Telegram **tidak** ditulis di `alertmanager.yml`. Alertmanager membacanya
dari file yang di-mount ke container:

```
secrets/bot_token   # isi token bot
secrets/chat_id     # isi chat id
```

Setup pertama kali:

```sh
mkdir -p secrets
printf '%s' '123456:AAxxxx' > secrets/bot_token
printf '%s' '123456789'      > secrets/chat_id
chmod 600 secrets/*
podman-compose up -d --force-recreate alertmanager
```

Folder `secrets/` masuk `.gitignore` (tidak ikut commit). Setelah ganti isi:
`curl -XPOST localhost:9093/-/reload`. Referensi di `alertmanager.yml`:
`bot_token_file` / `chat_id_file`.

## 8. Tambah / hapus service

- Tambah: buat `targets/<x>.json` → auto, ≤30 detik.
- Hapus: hapus file → target hilang ≤30 detik.

## 9. Setelah reboot

`restart: unless-stopped` aktif. Setup sekali:

```sh
systemctl --user enable --now podman.socket
loginctl enable-linger doni
```

Setelah login / reboot:

```sh
cd /home/doni/me/monitoring-stack && podman-compose up -d
```

## 10. Troubleshooting

| Gejala            | Cek                                                        |
|-------------------|------------------------------------------------------------|
| Service tak muncul| `curl <host>:8080/metrics` hidup? label `service` terisi?  |
| `up == 0`         | host:port di `targets/*.json` salah / beda network         |
| Panel kosong      | nama metric RED standar? datasource Prometheus = default?  |
| Error/**rate** No data | `rate()` butuh ≥2 sampel; 1 hit `/boom` tak terlihat → tembak berulang, range 15m |
| Alert tak kirim   | token Telegram valid di `alertmanager.yml`? rule `firing`? |

## 11. Pindah ke Docker (produksi)

Local memakai Podman; produksi memakai Docker. Config bersama yang **tidak berubah**:
`prometheus.yml`, `alerts.yml`, `targets/*.json`, `grafana-provisioning/`, `loki-config.yaml`, `alertmanager.yml`.

File khusus produksi:

| File                        | Keterangan                                        |
|-----------------------------|---------------------------------------------------|
| `docker-compose.prod.yml`   | compose untuk Docker (memuat `cadvisor`)          |
| `alloy-config-docker.alloy` | Alloy baca log container Docker dari file JSON    |

Jalankan di host Docker:

```sh
export GRAFANA_ADMIN_PASSWORD='ganti-password-kuat'
docker compose -f docker-compose.prod.yml up -d
```

Perbedaan penting vs local:

1. **Cara kerja container metrics**
   - Local (Podman rootless): cAdvisor tidak bisa membaca cgroup container → dashboard container kosong.
   - Docker: cAdvisor berjalan normal. **Aktifkan** job `cadvisor` di `prometheus.yml`
     (blok komentar di bagian bawah) lalu restart Prometheus.
2. **Sumber log**
   - Local: journald → Alloy (`alloy-config.alloy`).
   - Docker: log container JSON → Alloy (`alloy-config-docker.alloy`).
3. **Grafana password** di prod diambil dari `GRAFANA_ADMIN_PASSWORD` (wajib diset),
   tidak di-hardcode seperti di local.
4. Jangan pasang `podman-exporter` di Docker — tidak relevan.

> Setelah mengaktifkan `cadvisor`, tambahkan panel/dashboard container bila perlu
> (metric `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes`).
