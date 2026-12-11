from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from app.db import DbConn
from app.workflows.RAG.retrieval_augmented_generation import retrieval_augmented_generation

app = FastAPI(title="CERN RAG Chatbot")


class Message(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)


class Source(BaseModel):
    doc_id: str
    title: str
    chunk_id: str
    score: float


class AssistantMessage(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str
    sources: list[Source]


class ChatResponse(BaseModel):
    message: AssistantMessage


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest, conn: DbConn) -> ChatResponse:
    query = request.messages[-1].content
    result = retrieval_augmented_generation(query, conn)
    return ChatResponse(
        message=AssistantMessage(
            content=result.answer,
            sources=[
                Source(
                    doc_id=str(c.record_id),
                    title=c.title or "",
                    chunk_id=str(c.chunk_id),
                    score=c.score,
                )
                for c in result.chunks
            ],
        )
    )
