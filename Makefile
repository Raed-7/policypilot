PYTHON ?= python

.PHONY: install web-install api web test test-fast eval pdfs up down logs

install:
	$(PYTHON) -m pip install --index-url https://download.pytorch.org/whl/cpu torch
	$(PYTHON) -m pip install -r requirements-dev.txt
	cd web && npm ci

api:
	uvicorn policypilot.api.main:app --reload --port 8000

web-install:
	cd web && npm ci

web:
	cd web && npm run dev

test:
	$(PYTHON) -m pytest

test-fast:
	SKIP_SLOW=1 $(PYTHON) -m pytest

eval:
	$(PYTHON) -m evaluation.run

pdfs:
	$(PYTHON) scripts/build_sample_pdfs.py

up:
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f
