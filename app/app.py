from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="CERN RAG Chatbot")


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    return ChatResponse(response="Hello! This is a hardcoded response.")
