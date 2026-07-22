.PHONY: up down logs fmt lint test build

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f api worker

fmt:
	cd backend && black app tests && isort app tests

lint:
	cd backend && flake8 app tests && mypy app

test:
	cd backend && pytest -v

build:
	docker compose build
