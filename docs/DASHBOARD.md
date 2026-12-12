# Membaca Dashboard Service

Panduan untuk dashboard per service (`Services → <nama-service>`). Untuk navigasi
umum, lihat [USAGE.md](./USAGE.md) §2.

Dashboard ini dibuat otomatis oleh `scripts/gen-dashboards.py` dari `targets/*.json`.
Semua service punya 14 panel yang sama dalam 5 baris.

## Tata letak

```
┌─────────┬─────────┬─────────┬─────────┬─────────┬─────────┐
│   Up    │ Err 5xx │ p95 ms  │In-Flight│ Req/s   │ Mem RSS │  baris 1
├─────────┴─────────┼─────────┴─────────┴─────────┴─────────┤
│ Error 5xx by Path │ Live Log                            │  baris 2
├───────────────────┼─────────────────────────────────────┤
│ Req Rate by Path  │ Latency p95 per Path                │  baris 3
├───────────────────┴─────────────────────────────────────┤
│ Status Code Breakdown (lebar penuh)                     │  baris 4
├─────────┬─────────┬─────────┐
│ CPU %   │Goroutine│ Open FDs│                             baris 5
└─────────┴─────────┴─────────┘
```

Baris 1 punya **latar berwarna** (hijau / kuning / merah) agar kondisinya
terlihat dari jauh saat presentasi.

## Arti tiap panel

Kolom **kosong/0** penting: banyak orang panik melihat panel kosong padahal itu
artinya sehat.

| Baris | Panel | Arti | Kosong / 0 berarti |
|---|---|---|---|
| 1 | `Up` | service berhasil di-scrape Prometheus | service mati, mati jaringan, atau `targets/*.json` salah |
| 1 | `Error Rate 5xx (%)` | persen request 5xx dari **seluruh** request service itu | tidak ada error server |
| 1 | `Latency p95 (ms)` | 95% request selesai lebih cepat dari angka ini | tidak ada trafik |
| 1 | `In-Flight` | jumlah request yang **sedang** diproses saat ini | idle |
| 1 | `Request Rate (req/s)` | request per detik | tidak ada trafik |
| 1 | `Memory RSS` | RAM yang dipakai proses saat ini | service mati |
| 2 | `Error Rate 5xx by Path` | endpoint mana penyumbang error | **normal** — series baru muncul saat error terjadi |
| 2 | `Live Log` | log `error` / `warn` / `slow` terbaru dari Loki | tidak ada masalah |
| 3 | `Request Rate by Path` | trafik per endpoint | tidak ada trafik |
| 3 | `Latency p95 per Path` | endpoint mana yang lambat | tidak ada trafik |
| 4 | `Status Code Breakdown` | total trafik terbagi per kode status (stacked) | tidak ada trafik |
| 5 | `CPU Usage (%)` | CPU proses (100% = satu core penuh) | idle |
| 5 | `Goroutines` | jumlah goroutine Go aktif | service mati |
| 5 | `Open FDs` | file/socket yang terbuka | service mati |

### Kenapa p95, bukan rata-rata

Rata-rata menyembunyikan ekor lambat. Sepuluh request 10ms + satu request 3s
memberi rata-rata ~280ms — terlihat sehat. p95 akan menunjukkan 3s.

p95 = "pengalaman 95% pengguna". p99 lebih ekstrem; dipakai di alert
`ServiceHighLatencyP99*`.

### Kenapa Error Rate bisa 0 tapi Telegram bilang tinggi

Layar memakai jendela grafik (`$__rate_interval`, ~1 menit), sedangkan alert
memakai `[5m]`; pesan RESOLVED juga membawa nilai **terakhir saat firing**.
Angka yang berbeda itu wajar — bukan data hilang.

### Panel Resource hanya untuk service Go

Sumbernya metric bawaan library Prometheus:

| Panel | Metric |
|---|---|
| Memory RSS | `process_resident_memory_bytes` |
| CPU % | `process_cpu_seconds_total` |
| Open FDs | `process_open_fds` |
| Goroutines | `go_goroutines` |

Service non-Go (Python, Node, Java) punya `process_*` juga, tapi **tidak**
punya `go_goroutines` — panel itu akan kosong. Sesuaikan nama metric dengan
bahasa service.

## Cara membaca saat ada masalah

Ikuti urutan. Berhenti begitu penyebabnya ketemu.

### 1. Cek `Up` dulu

`Up = 0` atau merah → **berhenti di sini**. Semua panel lain tak akan bermakna
karena tidak ada data. Yang perlu dicek: apakah proses jalan, `host:port` di
`targets/*.json`, dan apakah bisa di-resolve dari container Prometheus.

```sh
podman exec monitoring-stack_prometheus_1 wget -qO- http://<host>:8080/metrics
```

### 2. `Up = 1`, error merah/oranye

1. Lihat **`Error Rate 5xx by Path`** → endpoint mana.
2. Baca **`Live Log`** di sebelahnya → pesan error-nya.
3. Ambil `request_id` dari log, lalu cari semua baris request itu:

   ```
   {service="<nama>"} | json | request_id="<id>"
   ```

Alasan: satu request bisa meninggalkan beberapa baris; `request_id` menyatukannya.

### 3. `Up = 1`, error 0, tapi ada yang mengeluh lambat

1. **`Latency p95`** di baris 1 → seberapa lambat secara keseluruhan.
2. **`Latency p95 per Path`** di baris 3 → endpoint mana.
3. **`Live Log`** → cari `level="slow"` (request >1 detik).

```
{service="<nama>"} | json | level="slow"
```

### 4. `Up = 1`, semuanya normal, tapi trafik hilang

Cek **`Request Rate`** di baris 1. Kalau 0 sementara `Up = 1`, alert
`ServiceNoTraffic` akan menyala setelah 30 menit. Biasanya masalah ada di
pemanggil (upstream/klien), bukan di service ini.

### 5. Semua normal, tapi memori/CPU naik terus

Baris 5. `Memory RSS` yang **monoton naik dan tak pernah turun** setelah trafik
berhenti menandakan kebocoran memori. `Goroutines` yang naik tanpa henti
menandakan goroutine bocor. Keduanya perlu profil aplikasi, bukan dashboard ini.

## Warna ambang batas

| Panel | Hijau | Oranye | Merah |
|---|---|---|---|
| `Up` | 1 | — | 0 |
| `Error Rate 5xx (%)` | <1% | 1–5% | >5% |
| `Latency p95 (ms)` | <250 | 250–500 | >500 |
| `CPU Usage (%)` | <70% | 70–90% | >90% |

Angka di atas untuk **tampilan**. Alert memakai ambang dan jendela berbeda
(`alerts.yml`), dan threshold latency disesuaikan `latency_tier` service
(`fast` / `normal` / `slow`).

## Kalau dashboard tak ada

Dashboard dibuat dari `targets/*.json`:

```sh
make dashboards
```

Muncul di Grafana ≤30 detik (provider `updateIntervalSeconds`). Dashboard
bersifat **read-only**: perubahan panel dilakukan di `scripts/gen-dashboards.py`
lalu commit, bukan lewat tombol Save di Grafana.
