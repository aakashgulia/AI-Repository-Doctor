# ================================================================
# AI Repository Doctor - Developer Makefile
# ================================================================

.PHONY: help install dev test lint format clean docker-build docker-up docker-down

PYTHON ?= python
PIP ?= pip
NPM ?= npm

help:
	@echo "Available commands:"
	@echo "  make install       Install backend and frontend dependencies"
	@echo "  make dev           Run backend and frontend dev servers"
	@echo "  make test          Run pytest suite"
	@echo "  make test-cov      Run pytest suite with coverage"
	@echo "  make lint          Run linter checks"
	@echo "  make format        Format codebase"
	@echo "  make clean         Remove build, cache, and temp files"
	@echo "  make docker-build  Build Docker containers"
	@echo "  make docker-up     Start Docker containers"
	@echo "  make docker-down   Stop Docker containers"

install:
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	cd frontend && $(NPM) install

test:
	$(PYTHON) -m pytest tests/ -v

test-cov:
	$(PYTHON) -m pytest tests/ -v --cov=app --cov-report=term-missing

lint:
	$(PYTHON) -m compileall -q app tests
	cd frontend && $(NPM) run lint

format:
	ruff format app tests || true

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	rm -rf .coverage htmlcov frontend/dist

docker-build:
	docker compose build

docker-up:
	docker compose up -d

docker-down:
	docker compose down
