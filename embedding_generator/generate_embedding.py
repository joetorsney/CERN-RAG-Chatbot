import ollama

OLLAMA_MODEL = "qwen3-embedding:0.6b"

def generate_embedding(text: str) -> list[float]:
    response = ollama.embed(model=OLLAMA_MODEL, input=text)
    return response.embeddings[0]

def generate_embedding_with_context(doc_title: str, section_title: str, chunk: str) -> list[float]:
    return generate_embedding(f"{doc_title}-{section_title}\n\n{chunk}")
