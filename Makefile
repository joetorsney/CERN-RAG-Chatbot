PYTHON := venv/bin/python
APP_IMAGE_NAME := "rag-bot"
PY_SOURCES := app database ingestion upload.py

-include .env
export

harvest:
	$(PYTHON) -m harvest.harvest_documents $(ARGS)

ingest:
	$(PYTHON) -m ingest.ingest_documents $(ARGS)

build:
	docker build -f Dockerfile -t ${APP_IMAGE_NAME} .

start: build
	docker run -t --network="host" --name rag-bot-server ${APP_IMAGE_NAME}

stop:
	-docker rm -f rag-bot-server

start-watch:
	nodemon

format:
	$(PYTHON) -m black $(PY_SOURCES)

lint:
	$(PYTHON) -m flake8 $(PY_SOURCES)

type-check:
	$(PYTHON) -m mypy $(PY_SOURCES)

test:
	$(PYTHON) -m pytest

check: lint type-check test

.PHONY: harvest ingest build start stop start-watch \
	format lint type-check test check
