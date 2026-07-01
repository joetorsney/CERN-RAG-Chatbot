from transformers import AutoTokenizer


CHUNK_SIZE = 512
CHUNK_OVERLAP = 64

_tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Embedding-0.6B")

def chunk_text(text: str) -> list[str]:
    tokens = _tokenizer.encode(text, add_special_tokens=False)
    step = CHUNK_SIZE - CHUNK_OVERLAP
    chunks = []
    for start in range(0, len(tokens), step):
        chunk_tokens = tokens[start : start + CHUNK_SIZE]
        chunks.append(_tokenizer.decode(chunk_tokens))
        if start + CHUNK_SIZE >= len(tokens):
            break
    return chunks
