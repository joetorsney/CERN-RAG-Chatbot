import ollama

OLLAMA_MODEL = "qwen3-embedding:0.6b"


def generate_embedding(text: str) -> list[float]:
    response = ollama.embed(model=OLLAMA_MODEL, input=text)
    return response.embeddings[0]


def generate_embedding_with_context(doc_title: str, section_title: str, chunk: str) -> list[float]:
    return generate_embedding(f"{doc_title}-{section_title}\n\n{chunk}")


def generate_embeddings_batch(doc_title: str, chunks: list[tuple[str, str]]) -> list[list[float]]:
    """Embed all (section_title, chunk) pairs in a single ollama request."""
    texts = [f"{doc_title}-{section_title}\n\n{chunk}" for section_title, chunk in chunks]
    response = ollama.embed(model=OLLAMA_MODEL, input=texts)
    return response.embeddings
