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

- **Services Overview** — tabel ringkas semua service (Service, env, Up, Rate, Error 5xx %, p95).
  - Dropdown **Env** untuk filter. Klik nilai kolom **Service** untuk drill-down.
  - Panel tambahan: Services Up / Down, Total Request Rate, Request rate & Latency p95 per service (grafik).
- **Folder `Services`** — satu dashboard per service (mis. `demo-app`), dibuat oleh
  `make dashboards`. Layout 6 baris:
  1. **Stat** (6 panel, latar berwarna): Up | Error Rate 5xx % | Latency p95 | In-Flight |
     Request Rate | Memory RSS
  2. **Error + bukti**: Error Rate 5xx by Path | Live Log
  3. **Diagnosis**: Request Rate by Path | Latency p95 per Path
  4. **Status**: Status Code Breakdown (lebar penuh)
  5. **Resource** (proses app, bukan container): CPU % | Goroutines | Open FDs
  6. **Jumlah error dari log** (Loki, ikut time picker): Error 5xx (range terpilih) |
     Gagal request 4xx (range terpilih) | Error 5xx per Path
- **Node Exporter Full** — CPU/RAM/disk host. **Tidak** diprovision (import manual).
- **Prometheus Self-Monitoring** — health Prometheus. **Tidak** diprovision.

Arti tiap panel, cara membaca saat ada masalah, dan ambang warna:
**[DASHBOARD.md](./DASHBOARD.md)**.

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

**Aturan log:** yang masuk Loki **hanya** `error` (5xx), `warn` (4xx), dan `slow`
(request >1 detik walau status 200). `/healthz` dan `/metrics` tidak pernah
dilog. Endpoint berjalan normal (`info`) juga dibuang agar storage hemat.

Grafana → **Explore** → datasource **Loki**. Dasar:

```
{service="demo-app"}
```

### Resep pencarian

`| json` **wajib** ada sebelum memfilter field (`path`, `status`, `request_id`,
`level`). Label stream (`service`, `job`) tak perlu `| json`.

| Mau cari | Query |
|---|---|
| Semua error | `{service="demo-app"} \| json \| level="error"` |
| Request lambat >1s | `{service="demo-app"} \| json \| level="slow"` |
| By path | `{service="demo-app"} \| json \| path="/orders"` |
| By status | `{service="demo-app"} \| json \| status >= 500` |
| By request_id | `{service="demo-app"} \| json \| request_id="03af7cdf0744d17c"` |
| By isi pesan error | `{service="demo-app"} \| json \| error=~"(?i)timeout\|refused"` |
| Endpoint lambat | `{service="demo-app"} \| json \| path="/boom" \| latency_ms > 500` |

Satu request lengkap: ambil `request_id` dari sembarang log, lalu filter
`request_id="..."` untuk melihat semua baris request itu (log + error + panic).

Hitung error per path (untuk panel):

```logql
sum by (path) (count_over_time({service="demo-app"} | json | level="error" [5m]))
```

## 7. Daftar alert

Semua rule ada di `alerts.yml`. Severity menentukan rute Telegram:
`critical` repeat 15m, `warning`/default 1h, `info` 6h.

**Service**

| Alert | Severity | For | Arti |
|---|---|---|---|
| `ServiceDown` | critical | 1m | `up == 0` — service tak bisa di-scrape |
| `ServiceHighErrorRate` | warning | 5m | rasio 5xx >5% |
| `ServiceHighErrorRateCritical` | critical | 5m | rasio 5xx >20% |
| `ServiceHighLatencyP95Fast` | warning | 5m | p95 >0.2s, service `latency_tier=fast` |
| `ServiceHighLatencyP95Normal` | warning | 5m | p95 >0.5s, tier `normal` (default) |
| `ServiceHighLatencyP95Slow` | warning | 5m | p95 >2s, tier `slow` |
| `ServiceHighLatencyP99Fast` | warning | 5m | p99 >0.5s, tier `fast` |
| `ServiceHighLatencyP99Normal` | warning | 5m | p99 >1s, tier `normal` |
| `ServiceHighLatencyP99Slow` | warning | 5m | p99 >4s, tier `slow` |
| `ServiceClientErrorSpike` | info | 10m | lonjakan 4xx (klien salah pakai API) |
| `ServiceNoTraffic` | info | 30m | up tapi 0 request 30 menit |
| `ServiceFrequentRestarts` | warning | 0m | `process_start_time` bergeser (restart) |

**SLO & error budget (availability 99.5% / 7 hari)**

Budget error = 0.5%. Burn-rate 1x berarti budget habis tepat 7 hari.

| Alert | Severity | For | Arti |
|---|---|---|---|
| `ServiceErrorBudgetBurnFast` | critical | 5m | >14.4x — budget habis ~11 jam, page |
| `ServiceErrorBudgetBurnMedium` | warning | 30m | >6x — page, tren jelas |
| `ServiceErrorBudgetBurnSlow` | info | 0m | >1x — akan habis sebelum SLO berakhir, tiket |

**Host (node-exporter)**

| Alert | Severity | For | Arti |
|---|---|---|---|
| `HighCpuUsage` | warning | 15m | CPU >85% |
| `LowMemory` | warning | 10m | memori tersisa <10% |
| `HighDiskUsage` | warning | 10m | disk >80% |
| `HighDiskUsageCritical` | critical | 5m | disk >90% |
| `HighLoadAverage` | warning | 15m | load > jumlah CPU |
| `HighSwapUsage` | warning | 10m | swap >80% |

**Infra monitoring**

| Alert | Severity | For | Arti |
|---|---|---|---|
| `PrometheusDown` | critical | 2m | Prometheus mati |
| `LokiDown` | critical | 2m | Loki mati |
| `AlertmanagerDown` | critical | 2m | Alertmanager mati |
| `MonitoringTargetDown` | warning | 5m | target infra (`node-exporter`/`alloy`) mati |
| `Watchdog` | info | — | dead-man switch: selalu firing; bila hilang, pipeline alert rusak |

`Watchdog` ditekan otomatis (inhibit) saat `ServiceDown`, `PrometheusDown`, atau
`AlertmanagerDown` aktif — biar tak dobel.

## 8. Cara membaca dashboard saat ada masalah

Ringkas. Versi rinci (per skenario, dengan query siap pakai):
**[DASHBOARD.md](./DASHBOARD.md)**.

1. Mulai dari **Services Overview**: `Services Down` > 0 atau kolom `Up = 0`.
2. Klik nama service → dashboard detail.
3. **Up** merah → service tak ter-scrape. Cek `targets/*.json` dan
   `curl <host>:8080/metrics`.
4. **Error Rate 5xx %** oranye/merah → lihat **Error Rate 5xx by Path** (baris 2),
   lalu **Live Log** (kanan baris 2).
5. Ambil `request_id` dari log error:
   `{service="..."} | json | request_id="<id>"` → semua baris request itu.
6. **Latency p95** tinggi tapi error 0 → **Latency p95 per Path** (baris 3).
7. **Memory RSS / CPU / Goroutines** naik terus → kemungkinan bocor; perlu profil
   aplikasi, bukan dashboard.
8. **Berapa error hari ini / tanggal tertentu?** Baris 6 dashboard (panel 15–17)
   menghitung dari log Loki, bukan metrik:

   | Panel | Query |
   |---|---|
   | Error 5xx (range terpilih) | `sum(count_over_time({service="..."} \| json \| level="error" [$__range]))` |
   | Gagal request 4xx (range terpilih) | `sum(count_over_time({service="..."} \| json \| level="warn" [$__range]))` |
   | Error 5xx per Path | `sum by (path) (count_over_time(... level="error" [$__interval]))` |

   `$__range` = total seluruh rentang time picker; `$__interval` = resolusi
   bucket (per menit saat zoom sempit, per hari saat rentang lebar). Jadi
   tinggal ubah time picker: **Today**, rentang custom tanggal, atau berapa
   hari lalu — query tak perlu diubah.

   Kenapa log, bukan metrik: `http_requests_total` **reset tiap redeploy**,
   jadi `increase(...[24h])` under-count. Log tak reset.

   **Batas:** retensi Loki 7 hari (`retention_period: 168h` di
   `loki-config.yaml`). Rentang lebih lama dari itu = panel kosong/0. Naikkan
   retensi kalau butuh sebulan, dengan konsekuensi disk.

## 9. Tambah alert baru

Edit `alerts.yml`, lalu reload Prometheus:

```sh
podman exec monitoring-stack_prometheus_1 kill -HUP 1
# atau
podman-compose up -d --force-recreate prometheus
```

Verifikasi: `curl -s localhost:9090/api/v1/rules` → semua `health=ok`.

### 9b. Alert dari UI Grafana (tanpa edit file)

Grafana 13 memakai **Grafana-managed alert rules**: rule dievaluasi Grafana,
dikirim lewat Contact point (bukan lewat `alerts.yml`/Alertmanager). Pilih ini
bila butuh alert per-endpoint tanpa campur tangan DevOps.

**Penting:** dashboard diprovision dengan `allowUiUpdates: false`, tetapi alert
rule dari UI tetap bisa disimpan ke DB Grafana — **tidak** hilang saat
`make dashboards` atau reload. Yang hilang: saat volume `grafana-data` dihapus.
Rule dari UI bukan source of truth; rule permanen tetap ditulis di `alerts.yml`.

Contoh: `GET /payments/{id}` di `demo-app` (500 saat `id=13`, 400 bila non-angka).

**Buat rule**

1. **Alerting → Alert rules → New alert rule**.
2. *Query and conditions*:
   - Name: `PaymentsHigh5xx`, Folder: `Services`,
     Evaluation group: `payments`, interval `1m`.
   - Datasource **Prometheus**.
   - A: `sum(rate(http_requests_total{job="services",service="demo-app",path="/payments/:id",status=~"5.."}[5m]))`
   - B: `sum(rate(http_requests_total{job="services",service="demo-app",path="/payments/:id"}[5m]))`
   - **Add expression → Math**: C = `$A / $B`
   - **Add expression → Reduce**: D = input C, `Last`
   - **Add expression → Threshold**: E = input D, `is above` `0.05`
   - Alert condition: **E**.
3. *Define alert* — pending period `5m`. Labels **wajib**:
   `severity=critical`, `service=demo-app`, `env=dev`, `team=demo`.
   Tanpa `severity`/`service`, route dan inhibit di `alertmanager.yml` tidak cocok.
   Summary: `5xx tinggi di endpoint /payments`
   Description: `Error rate {{ $values.A.Value }} dari {{ $values.B.Value }} request melebihi 5%`
4. *No data* → `OK`, *Error* → `OK` (jangan `Alerting`: trafik nol bukan insiden).
5. *Notification policy*: kosongkan agar masuk root route `telegram-notifier`
   berdasarkan label `severity`. Isi bila ingin Contact point terpisah.
6. **Save rule and exit**.

**Verifikasi**

```sh
curl -u admin:admin -s localhost:3000/api/v1/provisioning/alert-rules
curl -u admin:admin -s localhost:3000/api/alertmanager/grafana/api/v2/alerts
# picu: 60 request 5xx, tunggu 5m (+ evaluasi 1m)
for i in $(seq 1 60); do curl -s -o /dev/null localhost:8080/payments/13; done
```

Terbukti di stack ini: 40 request `/payments/13` → rasio 5xx 85% di 2 menit →
`ServiceHighErrorRateCritical` (threshold 25%) firing, lalu pulih setelah
jendela 5m bersih (~6 menit).

**Catatan `rate()` dan restart:** `http_requests_total` adalah counter, jadi
nilainya reset ke 0 saat `demo-app` di-restart. Counter reset membuat `rate()`
negatif dan **dibuang** sampai jendela range penuh — sekitar 5 menit tanpa data
setelah setiap redeploy. Jangan mengira alert/latency rusak kalau panel kosong
dan log Prometheus menampilkan `counter reset`.

**Template pesan Telegram**

Bila membuat Contact point Grafana (**Alerting → Contact points → New → Telegram**),
isian Telegram di UI tidak menerima `parse_mode`, jadi tag HTML tampil mentah.
Pakai template tanpa tag:

```
{{ if eq .Status "firing" }}FIRING{{ else }}RESOLVED{{ end }} [{{ .CommonLabels.severity }}]
{{ .CommonLabels.alertname }} — {{ .CommonLabels.service }}
{{ range .Alerts }}{{ .Annotations.summary }}
{{ .Annotations.description }}{{ end }}
```

Bila ingin `🚨 <b>FIRING</b>` dan `<code>` (parse HTML), jangan pakai Contact point
Grafana: pakai route `telegram-notifier` di `alertmanager.yml` (sudah `parse_mode: HTML`)
— template-nya sudah ada di sana. Memakai keduanya = pesan terkirim dua kali.

### 9c. Alert ber-link log (kontrak `endpoint_alert`)

Alert mana pun — endpoint apa pun, tim apa pun — dikirim ke Telegram bila
punya label `endpoint_alert=true`. Route-nya sudah ada di
`grafana-provisioning/alerting/policies.yaml`, jadi tak perlu diubah per
endpoint.

Setiap rule yang memakai kontrak ini menyertakan tiga annotation:

| Annotation | Isi |
|---|---|
| `summary` | satu baris judul alert |
| `description` | detail angka (error rate, request/s) |
| `pagelink` | URL Explore ke log terfilter — buat pakai `scripts/log-link.py` |

Template contact point menampilkan `pagelink` hanya bila ada; rule tanpa
annotation itu tetap terkirim tanpa link.

**Membuat `pagelink`**

```sh
python3 scripts/log-link.py --service demo-app --path /payments/:id --level error
python3 scripts/log-link.py --service demo-app --path /payments/:id --level warn --status 400
```

Tempel output apa adanya ke annotation `pagelink`. Script mengambil UID
datasource Loki dari API Grafana (default `admin:admin` di `localhost:3000`),
bukan hardcode.

**Level log wajib cocok**

| Metrik | Level log | Annotation |
|---|---|---|
| `status=~"5.."` | `error` | `--level error` |
| `status=~"4.."` | `warn` | `--level warn --status 400` |

Salah level = link terbuka kosong.

**Batas:** label `path` hanya ada di log, tidak di metrik alert. Jadi `--path`
harus ditulis literal dan tak bisa diturunkan otomatis dari label alert.

**Checklist rule baru**

1. `Alerting → Alert rules → + New alert rule`
2. Isi query + threshold
3. Label `endpoint_alert=true`
4. Annotation `summary`, `description`, `pagelink`
5. Save — langsung terkirim lewat route yang sama

## 10. Kredensial Telegram (secrets)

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

## 11. Tambah / hapus service

- Tambah: buat `targets/<x>.json` → auto, ≤30 detik.
- Hapus: hapus file → target hilang ≤30 detik.

## 12. Setelah reboot

`restart: unless-stopped` aktif. Setup sekali:

```sh
systemctl --user enable --now podman.socket
loginctl enable-linger doni
```

Setelah login / reboot:

```sh
cd /home/doni/me/monitoring-stack && podman-compose up -d
```

## 13. Troubleshooting

| Gejala            | Cek                                                        |
|-------------------|------------------------------------------------------------|
| Service tak muncul| `curl <host>:8080/metrics` hidup? label `service` terisi?  |
| `up == 0`         | host:port di `targets/*.json` salah / beda network         |
| Panel kosong      | nama metric RED standar? datasource Prometheus = default?  |
| Error/**rate** No data | `rate()` butuh ≥2 sampel; 1 hit `/boom` tak terlihat → tembak berulang, range 15m |
| Alert tak kirim   | token Telegram valid di `alertmanager.yml`? rule `firing`? |

## 14. DevOps: setup self-service (sekali)

Setelah setup ini, developer menambah service lewat PR sendiri — DevOps tidak
dipanggil lagi. Alur developer: [CONTRIBUTING.md](../CONTRIBUTING.md).

**1. Repo & branch protection**

- Branch `master` di GitHub → Settings → Branches → required check
  **Validate targets** (dari workflow di bawah).
- Actions: Settings → General → Workflow permissions = **Read and write**
  (dibutuhkan `gh pr merge`); izinkan *Allow GitHub Actions to create and
  approve pull requests* bila memakai auto-merge.

**2. CI**

`.github/workflows/validate-targets.yml` sudah ada. Jalankan manual untuk uji:

```sh
python3 scripts/validate-targets.py
docker run --rm -v "$PWD/alerts.yml:/alerts.yml:ro" \
  --entrypoint promtool prom/prometheus check rules /alerts.yml
```

Auto-merge hanya terjadi bila file yang berubah **semua** di `targets/*.json`.
Perubahan `prometheus.yml`/`alerts.yml` tetap perlu review DevOps.

**3. Cron di server (yang menjalankan podman-compose)**

```sh
chmod +x scripts/autopull.sh
crontab -e
# tambahkan:
*/2 * * * * /home/doni/me/monitoring-stack/scripts/autopull.sh >> /tmp/monitoring-autopull.log 2>&1
```

`autopull.sh` = `git pull --ff-only` + `make dashboards`. Tidak me-restart
container: Prometheus (`refresh_interval: 30s`) dan Grafana
(`updateIntervalSeconds: 30`) memuat ulang sendiri.

Server **tidak boleh** punya commit lokal — `--ff-only` akan gagal dan alasannya
tercatat di `/tmp/monitoring-autopull.log`.

**4. Dashboard read-only dari file**

`grafana-provisioning/dashboards/provider.yaml` memakai `allowUiUpdates: false`.
Artinya dashboard hanya berasal dari `grafana-provisioning/dashboards/files/`.
Mengubah panel harus lewat `scripts/gen-dashboards.py` lalu commit — bukan
lewat tombol Save di UI.

**Total waktu merge → tampil di Grafana: ≤2,5 menit.**

## 15. Pindah ke Docker (produksi)


Local memakai Podman; produksi memakai Docker. Config bersama yang **tidak berubah**:
`prometheus.yml`, `alerts.yml`, `targets/*.json`, `grafana-provisioning/`, `loki-config.yaml`, `alertmanager.yml`.

File khusus produksi:

| File                        | Keterangan                                        |
|-----------------------------|---------------------------------------------------|
| `docker-compose.prod.yml`   | compose untuk Docker                              |
| `alloy-config-docker.alloy` | Alloy baca log container Docker dari file JSON    |

Jalankan di host Docker:

```sh
export GRAFANA_ADMIN_PASSWORD='ganti-password-kuat'
docker compose -f docker-compose.prod.yml up -d
```

Perbedaan penting vs local:

1. **Sumber log**
   - Local: journald → Alloy (`alloy-config.alloy`).
   - Docker: log container JSON → Alloy (`alloy-config-docker.alloy`).
2. **Grafana password** di prod diambil dari `GRAFANA_ADMIN_PASSWORD` (wajib diset),
   tidak di-hardcode seperti di local.
3. Jangan pasang `podman-exporter` di Docker — tidak relevan.
