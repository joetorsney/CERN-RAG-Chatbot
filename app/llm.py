import os
from functools import lru_cache

from openai import OpenAI

LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4.1-mini")


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    return OpenAI(
        base_url=os.environ.get("LLM_BASE_URL") or None,  # None -> api.openai.com
        # Fall back to the embedding key so one OpenAI key is enough.
        api_key=os.environ.get("LLM_API_KEY") or os.environ["EMBEDDING_API_KEY"],
    )


def complete(system: str, user: str, model: str = LLM_MODEL) -> str:
    response = _client().chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return response.choices[0].message.content or ""
