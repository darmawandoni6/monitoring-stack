.PHONY: up down dashboards logs

up:
	podman-compose up -d

down:
	podman-compose down

# Regenerate dashboard per service dari targets/*.json
dashboards:
	python3 scripts/gen-dashboards.py

logs:
	podman-compose logs -f
