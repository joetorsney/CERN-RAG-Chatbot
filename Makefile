PYTHON := venv/bin/python
APP_IMAGE_NAME := "rag-bot"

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
