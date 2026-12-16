# CERN-RAG-Chatbot
A RAG chatbot for querying the CMS Physics Analysis Summaries, harvested from [INSPIRE](https://inspirehep.net) and the CERN Document Server.

## Results

Retrieval on 100 LLM-generated questions (k = 5; hybrid fuses 50 candidates from each retriever with Reciprocal Rank Fusion):

| Retriever | Chunk hit rate | Chunk MRR | Paper hit rate | Paper MRR |
| --- | --- | --- | --- | --- |
| Dense (pgvector) | 0.65 | 0.51 | 0.80 | 0.71 |
| BM25 | 0.67 | 0.52 | 0.83 | 0.70 |
| Hybrid (RRF) | **0.80** | **0.60** | **0.91** | **0.77** |

Hybrid search finds the exact source passage for 80% of questions, against 65% for dense search and 67% for BM25. The main remaining failure modes are near-duplicate papers, unit mismatches between question and text, and answers buried in long chunks. See [docs/RESULTS.md](docs/RESULTS.md) for the method, failure analysis and next steps.

## Setup

Requires Python 3.10+ and Docker.

Install dependencies into a local `venv`:

```
make install
```

This creates `venv/` if it doesn't exist and installs the API, ingestion and dev requirements from `requirements/`.

### Database

The project uses PostgreSQL 17 with the [pgvector](https://github.com/pgvector/pgvector) extension for vector search and [pg_textsearch](https://github.com/timescale/pg_textsearch) for BM25. pg_textsearch needs Postgres 17+ and has to be in `shared_preload_libraries`, so `database/Dockerfile` builds an image (`rag-bot-db:pg17`) with both. To run it locally in Docker:

```
make db-start    # build the image and start the container (creates it on first run)
make db-schema   # load database/schema.sql
```

The defaults are user `ragbot`, password `ragbot`, database `cds`, on `127.0.0.1:5433`, and the Makefile passes them to the scripts. To change them, create a `.env` file in the repo root (it's git-ignored and loaded by the Makefile):

```
DB_HOST=127.0.0.1
DB_PORT=5433
DB_USER=ragbot
DB_PASS=ragbot
DB_NAME=cds
PDF_DIR=~/Documents/data/rag-docs
EMBEDDING_API_KEY=sk-...
```

`PDF_DIR` is where `make ingest` saves downloaded PDFs (default `~/Documents/data/rag-docs`).

Embeddings come from OpenAI's `text-embedding-3-small`, using the API key in `EMBEDDING_API_KEY`. Set `EMBEDDING_MODEL` to use another model (e.g. `text-embedding-3-large`), `EMBEDDING_BASE_URL` to use any other OpenAI-compatible provider instead, and `EMBEDDING_BATCH_SIZE` to change how many texts go in one request (default 64).

The embedding column is `vector(1024)`. The model's native size is 1536; we request 1024 via `dimensions`, and truncate and renormalise client-side in case a provider ignores that. Each chunk records the model that embedded it in `chunk.embedding_model`. If you change the dimension, change `EMBEDDING_DIM` in `embeddings/generate_embedding.py` and `database/schema.sql` together.

| Command | What it does |
| --- | --- |
| `make db-start` | Start the database container |
| `make db-stop` | Stop it (data is kept) |
| `make db-schema` | Load the schema (safe to re-run) |
| `make db-shell` | Open a `psql` shell in the database |
| `make db-reset` | Delete the container **and all its data** |

## Usage

| Command | What it does |
| --- | --- |
| `make harvest-inspire` | Harvest record metadata and PDF links from INSPIRE into the `documents` table |
| `make harvest-cds` | Harvest record metadata from CDS into the `documents` table |
| `make ingest` | Download and ingest the harvested documents |
| `make browser-download` | Download the PDFs by hand through your browser (see below) |
| `make eval-test-set` | Generate a retrieval test set in `evals/test_sets/<timestamp>/` (see below) |
| `make eval-retrieval ARGS=top_k` | Score a retriever on the test set (see below) |
| `make start` | Build and run the API in Docker |
| `make start-watch` | Run the API with auto-reload (nodemon) |
| `make mcp` | Run the MCP server over stdio (see below) |
| `make check` | Lint, type-check and run tests |

Pass script arguments with `ARGS`, e.g. `make harvest-inspire ARGS="--limit 10"`. Run `make harvest-inspire ARGS=--help` to see the options.

### MCP server

`app/mcp/server.py` lets an agent search the chunks over [MCP](https://modelcontextprotocol.io). It has two tools:

- `search_chunks(query, k=5)` runs the `hybrid` retriever and returns each chunk's id, text and score with its paper's title and CDS record id.
- `get_neighboring_chunks(chunk_id, before=2, after=2)` returns the chunks around one from a search, in reading order and without the chunk itself, for when a passage stops short of the answer. `before` and `after` go up to 5.

Each tool has its own directory in `app/mcp/tools/`, with its tests, and is registered in `server.py`.

The client starts the server itself, over stdio. To add it to Claude Code, run this from the repo root:

```
claude mcp add cern-rag -- make -s --no-print-directory -C "$PWD" mcp
```

For other clients, use `make` as the command with the same arguments, giving the repo's absolute path. Going through `make` loads `.env`; the database has to be running (`make db-start`). `make install` installs the MCP SDK.

### Harvesting

`make harvest-inspire` takes records from the [INSPIRE](https://inspirehep.net) literature API (by default, report numbers matching `CMS-PAS*`), whose PDF links `make ingest` can download directly. `make harvest-cds` harvests from the CDS OAI-PMH feed, but CDS's PDF links are behind a bot check (see below).

Each row's `source` column says which harvester it came from (`cds` or `inspire`). Rows are keyed by CDS record id, which INSPIRE also gives, so running both harvesters doesn't duplicate records: `harvest-inspire` switches existing CDS rows that haven't been ingested yet over to the INSPIRE PDF link and queues them for download again. If your database predates the `source` column, run `make db-schema` to add it.

### Test Set Generation

`make eval-test-set` samples random chunks (at most one per paper), has an LLM (gpt-6.2-sol from OpenAI) write a question that each one answers, and saves them to `evals/test_sets/<timestamp>/test_set.jsonl`, one `{question, source_chunk_id, source_paper_id}` per line. Chunks with no real content, such as plot axis labels, are skipped and replaced from another paper.

Questions in the test set are split into two types, "exact" and "paraphrased". The aim is a mix of questions that separates sparse (keyword) search, which does well on lexical queries, from dense (vector) search, which does well on semantic ones.

### Evals

Each run makes a new timestamped directory; pass `ARGS="--output path/to/file.jsonl"` to write elsewhere (an existing file is only overwritten with `--force`). Test sets are meant to be committed so that runs are comparable. `source_chunk_id` is the `chunk.id` in the database, so regenerate the test set if you reset the database or change the chunking.

`make eval-retrieval ARGS=top_k` runs a retriever, as named in `app/retrievers/registry.py`, on every question in the newest `evals/test_sets/<timestamp>/test_set.jsonl` (or the file given with `--test-set`). Set its params with e.g. `ARGS="top_k --params '{\"k\": 10}'"`.

| Retriever | Search | Params |
|-----------|--------|--------|
| `top_k` | Vector | `k`: chunks to retrieve (default 5) |
| `bm25` | Keyword | `k`: chunks to retrieve (default 5) |
| `hybrid` | Vector and keyword, fused with Reciprocal Rank Fusion | `k`: chunks to retrieve (default 5)<br>`candidates`: chunks taken from each search before fusion (default 50)<br>`rrf_k`: the RRF constant (default 60) |

It reports, for the source chunk and for any chunk from the source paper:

- **hit rate**: the share of questions for which it was retrieved at all
- **MRR**: the mean of 1/rank, counting 0 when it wasn't retrieved

Questions whose source chunk wasn't retrieved are written to `evals/logs/<retriever>-<time>.log` (git-ignored), with the expected chunk and the chunks retrieved instead.
