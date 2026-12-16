PYTHON := venv/bin/python
APP_IMAGE_NAME := "rag-bot"
PY_SOURCES := app database embeddings evals ingestion upload.py

-include .env
export

# Local Postgres (pgvector + pg_textsearch, built from database/Dockerfile); override in .env
DB_CONTAINER ?= rag-bot-db
DB_IMAGE ?= rag-bot-db:pg17
DB_VOLUME ?= rag-bot-pgdata-pg17
DB_USER ?= ragbot
DB_PASS ?= ragbot
DB_NAME ?= cds
DB_PORT ?= 5433

install:
	test -d venv || python3 -m venv venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements/api.txt -r requirements/ingestion.txt -r requirements/dev.txt

db-build:
	@case '$(DB_IMAGE)' in pgvector/*) echo "DB_IMAGE=$(DB_IMAGE) is an upstream image; building would overwrite it. Set DB_IMAGE (e.g. in .env) to rag-bot-db:pg17." >&2; exit 1;; esac
	docker build -f database/Dockerfile -t $(DB_IMAGE) database

db-start: db-build
	@if docker ps -a --format '{{.Names}}' | grep -qx $(DB_CONTAINER); then \
		docker start $(DB_CONTAINER) >/dev/null; \
	else \
		docker run -d --name $(DB_CONTAINER) \
			-e POSTGRES_USER=$(DB_USER) \
			-e POSTGRES_PASSWORD=$(DB_PASS) \
			-e POSTGRES_DB=$(DB_NAME) \
			-p 127.0.0.1:$(DB_PORT):5432 \
			-v $(DB_VOLUME):/var/lib/postgresql/data \
			$(DB_IMAGE) >/dev/null; \
	fi
	@echo "Waiting for Postgres..."
	@until docker exec $(DB_CONTAINER) pg_isready -U $(DB_USER) -d $(DB_NAME) -q; do sleep 1; done
	@echo "Postgres is up on 127.0.0.1:$(DB_PORT)"

db-stop:
	-docker stop $(DB_CONTAINER)

db-schema:
	docker exec -i $(DB_CONTAINER) psql -v ON_ERROR_STOP=1 -U $(DB_USER) -d $(DB_NAME) < database/schema.sql

db-shell:
	docker exec -it $(DB_CONTAINER) psql -U $(DB_USER) -d $(DB_NAME)

db-reset:
	-docker rm -f $(DB_CONTAINER)
	-docker volume rm $(DB_VOLUME)

harvest-cds:
	$(PYTHON) -m ingestion.harvest.harvest_cds $(ARGS)

harvest-inspire:
	$(PYTHON) -m ingestion.harvest.harvest_inspire $(ARGS)

ingest:
	$(PYTHON) -m ingestion.ingest.ingest_documents $(ARGS)

browser-download:
	$(PYTHON) -m ingestion.browser_download.browser_download $(ARGS)

eval-test-set:
	$(PYTHON) -m evals.test_set_generator $(ARGS)

eval-retrieval:
	$(PYTHON) -m evals.eval_retrieval $(ARGS)

build:
	docker build -f Dockerfile -t ${APP_IMAGE_NAME} .

start: build
	docker run -t --network="host" --env-file .env --name rag-bot-server ${APP_IMAGE_NAME}

stop:
	-docker rm -f rag-bot-server

start-watch:
	nodemon

# MCP server over stdio; @ because stdout must carry nothing but the protocol
mcp:
	@$(PYTHON) -m app.mcp_server

format:
	$(PYTHON) -m black $(PY_SOURCES)

lint:
	$(PYTHON) -m flake8 $(PY_SOURCES)

type-check:
	$(PYTHON) -m mypy $(PY_SOURCES)

test:
	$(PYTHON) -m pytest

check: lint type-check test

.PHONY: install db-build db-start db-stop db-schema db-shell db-reset harvest-cds harvest-inspire ingest browser-download eval-test-set eval-retrieval build start stop start-watch mcp \
	format lint type-check test check
