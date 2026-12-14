# Postgres 17 with pgvector and pg_textsearch (BM25). pg_textsearch needs Postgres 17+
# and must be preloaded, which the CMD below does.
FROM pgvector/pgvector:pg17

ARG PG_TEXTSEARCH_VERSION=1.6.1

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends build-essential ca-certificates curl \
        postgresql-server-dev-$PG_MAJOR; \
    curl -fsSL "https://github.com/timescale/pg_textsearch/releases/download/v${PG_TEXTSEARCH_VERSION}/pg_textsearch-${PG_TEXTSEARCH_VERSION}.tar.gz" \
        | tar -xz -C /tmp; \
    make -C "/tmp/pg_textsearch-${PG_TEXTSEARCH_VERSION}"; \
    make -C "/tmp/pg_textsearch-${PG_TEXTSEARCH_VERSION}" install; \
    rm -rf "/tmp/pg_textsearch-${PG_TEXTSEARCH_VERSION}"; \
    apt-get purge -y --auto-remove build-essential curl postgresql-server-dev-$PG_MAJOR; \
    rm -rf /var/lib/apt/lists/*

CMD ["postgres", "-c", "shared_preload_libraries=pg_textsearch"]
