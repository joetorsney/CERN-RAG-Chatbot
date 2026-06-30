PYTHON := venv/bin/python

-include .env
export

harvest:
	$(PYTHON) -m harvest.harvest_documents $(ARGS)

ingest:
	$(PYTHON) -m ingest.ingest_documents $(ARGS)

.PHONY: harvest ingest
