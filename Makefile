.PHONY: up down dev seed reset logs clean

# Start all services (dev mode — no Caddy)
up:
	docker-compose up -d --build

# Start all services (production — with Caddy TLS)
up-prod:
	docker-compose --profile prod up -d --build

# Stop all services
down:
	docker-compose down

# Run FastAPI dev server locally (outside Docker)
dev:
	cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Seed the database with synthetic data
seed:
	docker-compose exec backend python -m scripts.seed_fake_data

# Seed locally (outside Docker)
seed-local:
	cd backend && python -m scripts.seed_fake_data

# Reset: truncate all tables and reseed
reset:
	docker-compose exec backend python -m scripts.seed_fake_data --reset

# View logs
logs:
	docker-compose logs -f

# View backend logs only
logs-backend:
	docker-compose logs -f backend

# Remove all volumes (DESTRUCTIVE)
clean:
	docker-compose down -v --remove-orphans
