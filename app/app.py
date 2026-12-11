from typing import Any, Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field, ValidationError, model_validator
from pydantic_core import InitErrorDetails

from app.db import DbConn
from app.retrievers.registry import build_retriever
from app.workflows.RAG.retrieval_augmented_generation import retrieval_augmented_generation

app = FastAPI(title="CERN RAG Chatbot")


class Message(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class RetrievalConfig(BaseModel):
    # Anything left out is filled in from the defaults in app/retrievers/registry.py.
    retriever: str | None = None
    params: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _check_buildable(self) -> "RetrievalConfig":
        # Any ValueError raised here becomes a 422 for the request.
        try:
            build_retriever(self.retriever, self.params)
        except ValidationError as e:
            # Bad params: report them at config.params.<name> rather than config.<name>.
            raise ValidationError.from_exception_data(
                e.title, [_under("params", err) for err in e.errors()]
            ) from None
        return self


def _under(field: str, err: Any) -> InitErrorDetails:
    details = InitErrorDetails(type=err["type"], loc=(field, *err["loc"]), input=err["input"])
    if "ctx" in err:
        details["ctx"] = err["ctx"]
    return details


class ChatRequest(BaseModel):
    messages: list[Message] = Field(min_length=1)
    config: RetrievalConfig = Field(default_factory=RetrievalConfig)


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
    retrieve = build_retriever(request.config.retriever, request.config.params)
    result = retrieval_augmented_generation(query, conn, retrieve)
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
