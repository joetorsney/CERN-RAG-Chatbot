import argparse
import glob
import os
import sys
import time
import pypdf
from ingestion.splitter import filter_sections
from ingestion.splitter.splitter import split_sections
from ingestion.embedding_generator.chunk_text import chunk_text
from embeddings.generate_embedding import (
    EMBEDDING_MODEL,
    generate_embeddings_batch,
)
from database.connect import get_connection
from database.query import run_query, to_pgvector

DEFAULT_PDF_DIR = os.path.join(os.path.dirname(__file__), "scripts", "pdfs")


def pdf_to_text(filepath):
    with open(filepath, "rb") as f:
        reader = pypdf.PdfReader(f)
        title = (reader.metadata or {}).get("/Title") or os.path.splitext(
            os.path.basename(filepath)
        )[0]
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return title, text


def generate_embdeddings_for_sections(filepath, doc_title, sections):
    chunks_flat = [
        (section_title, chunk) for section_title, text in sections for chunk in chunk_text(text)
    ]

    print(f"Found {len(chunks_flat)} chunks for {filepath}. Generating embeddings ...")

    start = time.time()
    embeddings = generate_embeddings_batch(doc_title, chunks_flat)
    elapsed = time.time() - start

    print(f"Generated {len(embeddings)} embeddings for {filepath} ({elapsed:.2f}s)")

    return chunks_flat, embeddings


def store_document_fulltext(conn, record_id, raw_text):
    run_query(conn, "upsert_document_fulltext", (record_id, raw_text, "pypdf"))
    conn.commit()


def store_chunks(conn, record_id, chunks_flat, embeddings, source_set=None, pub_date=None):
    for chunk_index, ((_, chunk), embedding) in enumerate(zip(chunks_flat, embeddings)):
        run_query(
            conn,
            "upsert_chunk",
            (
                record_id,
                chunk_index,
                chunk,
                source_set,
                pub_date,
                to_pgvector(embedding),
                EMBEDDING_MODEL,
            ),
        )
    conn.commit()


def main(filepath):
    record_id = int(os.path.splitext(os.path.basename(filepath))[0])

    doc_title, full_text = pdf_to_text(filepath)
    sections = split_sections(full_text)
    filtered_sections = [(t, b) for t, b in sections if filter_sections(t, b)]

    chunks_flat, embeddings = generate_embdeddings_for_sections(
        filepath, doc_title, filtered_sections
    )

    conn = get_connection()
    try:
        rows = run_query(conn, "get_document_meta", (record_id,))
        source_set, pub_date = rows[0] if rows else (None, None)

        store_document_fulltext(conn, record_id, full_text)
        store_chunks(
            conn, record_id, chunks_flat, embeddings, source_set=source_set, pub_date=pub_date
        )
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("filepath", nargs="?")
    args = parser.parse_args()

    if args.filepath:
        path = args.filepath
    else:
        pdfs = sorted(glob.glob(os.path.join(DEFAULT_PDF_DIR, "*.pdf")))
        if not pdfs:
            print("No PDFs found in", DEFAULT_PDF_DIR, file=sys.stderr)
            sys.exit(1)
        path = pdfs[0]
        print(f"No filepath given, using: {path}", file=sys.stderr)

    main(path)
