#!/bin/sh
# Cron di server: tarik target baru dari git lalu regenerate dashboard.
#
# Pasang di crontab (sekali, oleh DevOps):
#   */2 * * * * /path/ke/monitoring-stack/scripts/autopull.sh >> /tmp/monitoring-autopull.log 2>&1
#
# Tidak me-restart apa pun: Prometheus (file_sd 30s) dan Grafana (provider
# 30s) memuat ulang sendiri. Server tidak boleh punya commit lokal --
# --ff-only akan gagal dan alasannya masuk log.
set -eu

cd "$(dirname "$0")/.."

echo "[$(date -Is)] autopull start"
git pull --ff-only --quiet
python3 scripts/gen-dashboards.py
echo "[$(date -Is)] autopull done"
