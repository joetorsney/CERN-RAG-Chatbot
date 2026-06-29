import glob
import os
import sys
import time
import pypdf
from splitter import filter_sections
from splitter.splitter import split_sections
from embedding_generator.chunk_text import chunk_text
from embedding_generator.generate_embedding import generate_embedding_with_context

DEFAULT_PDF_DIR = os.path.join(os.path.dirname(__file__), "scripts", "pdfs")

def pdf_to_text(filepath):
    with open(filepath, "rb") as f:
        reader = pypdf.PdfReader(f)
        title = (reader.metadata or {}).get("/Title") or os.path.splitext(os.path.basename(filepath))[0]
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return title, text

def generate_embdeddings_for_sections(filepath, doc_title, sections):
    chunks_flat = [
        (section_title, chunk)
        for section_title, text in sections
        for chunk in chunk_text(text)
    ]

    print(f'Found {len(chunks_flat)} chunks for {filepath}. Generating embeddings ...')

    start = time.time()
    embeddings = [
        generate_embedding_with_context(doc_title, section_title, chunk)
        for section_title, chunk in chunks_flat
    ]
    elapsed = time.time() - start

    print(f'Generated {len(embeddings)} embeddings for {filepath} ({elapsed:.2f}s)')

    return embeddings

def main(filepath):
    doc_title, full_text = pdf_to_text(filepath)
    sections = split_sections(full_text)
    filtered_sections = [(t, b) for t, b in sections if filter_sections(t, b)]
    
    embeddings = generate_embdeddings_for_sections(filepath, doc_title, filtered_sections)

    return embeddings

if __name__ == "__main__":
    if len(sys.argv) > 1:
        path = sys.argv[1]
    else:
        pdfs = sorted(glob.glob(os.path.join(DEFAULT_PDF_DIR, "*.pdf")))
        if not pdfs:
            print("No PDFs found in", DEFAULT_PDF_DIR, file=sys.stderr)
            sys.exit(1)
        path = pdfs[0]
        print(f"No filepath given, using: {path}", file=sys.stderr)

    main(path)