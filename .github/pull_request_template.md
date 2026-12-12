## Service yang dipantau

- **Nama service**: `...` (sama dengan `labels.service`)
- **Host:port metric**: `...:8080`
- **Env**: `dev` / `staging` / `prod`
- **Team**: `...`

## Cek sebelum submit

- [ ] `GET http://<host:8080>/metrics` merespons dari dalam jaringan `monitoring-stack_monitoring`
- [ ] Metric RED tersedia: `http_requests_total`, `http_request_duration_seconds`
- [ ] File baru: `targets/<nama-service>.json` (hanya file ini yang diubah)
- [ ] `python3 scripts/validate-targets.py` lolos di lokal

Setelah merge, dashboard muncul di Grafana ≤2,5 menit (Services → `<nama-service>`).
