.PHONY: help migrate dev backend frontend test test-backend test-frontend test-e2e lint

help:
	@echo "Available targets:"
	@echo "  make migrate       - Run Alembic migrations against local PostgreSQL"
	@echo "  make backend       - Start FastAPI backend on 127.0.0.1:8000"
	@echo "  make frontend      - Start Next.js frontend on 127.0.0.1:3000"
	@echo "  make dev           - Start backend and frontend concurrently (127.0.0.1)"
	@echo "  make test-backend  - Run backend pytest suite"
	@echo "  make test-frontend - Run frontend Vitest unit tests"
	@echo "  make test-e2e      - Run Playwright E2E suite"
	@echo "  make test          - Run backend + frontend unit tests"
	@echo "  make lint          - Run ruff, tsc, and eslint"

migrate:
	cd backend && .venv/bin/alembic upgrade head

backend:
	cd backend && .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --reload

frontend:
	cd frontend && npm run dev

dev:
	@trap 'kill 0' EXIT; \
	(cd backend && .venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --reload) & \
	(cd frontend && npm run dev) & \
	wait

test-backend:
	cd backend && .venv/bin/pytest -v

test-frontend:
	cd frontend && npm run test:unit

test-e2e:
	cd frontend && npm run test:e2e

test: test-backend test-frontend

lint:
	cd backend && .venv/bin/ruff check src main.py
	cd frontend && npm run type-check && npm run lint
