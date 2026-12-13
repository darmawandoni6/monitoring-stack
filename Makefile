.PHONY: up down dashboards logs log-link

up:
	podman-compose up -d

down:
	podman-compose down

# Regenerate dashboard per service dari targets/*.json
dashboards:
	python3 scripts/gen-dashboards.py

logs:
	podman-compose logs -f

# Buat URL Explore ke log terfilter untuk annotation `pagelink` alert Grafana.
# Contoh: make log-link ARGS="--service demo-app --path /payments/:id --level error"
log-link:
	python3 scripts/log-link.py $(ARGS)
