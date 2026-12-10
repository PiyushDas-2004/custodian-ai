.PHONY: setup up down clean test seed train evaluate monitor smoke workflow-smoke

setup:
	python -m pip install -r backend/requirements.txt
	npm --prefix frontend ci

up:
	docker compose up --build -d --wait

down:
	docker compose down

clean:
	docker compose down --remove-orphans

test:
	python -m pytest backend/tests
	npm --prefix frontend run lint
	npm --prefix frontend run typecheck

seed:
	python -m datasets.generators.generate --size 1000 --output data/synthetic.json

train:
	python -m ml.training.train --size 10000 --output data/fraud-model.joblib

evaluate:
	python -m evaluations.run --output data/evaluation.json

monitor:
	docker compose --profile monitoring up -d --wait

smoke:
	python scripts/smoke.py

workflow-smoke:
	python scripts/workflow_smoke.py
