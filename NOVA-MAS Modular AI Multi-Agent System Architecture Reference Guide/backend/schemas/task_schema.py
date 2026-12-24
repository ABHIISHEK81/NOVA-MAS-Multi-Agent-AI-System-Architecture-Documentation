from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    query: str = Field(min_length=1, max_length=20_000)
    conversation_id: str | None = Field(default=None, max_length=128)


class Subtask(BaseModel):
    id: str
    description: str
    agent_type: str


class AgentResult(BaseModel):
    agent: str
    content: str


class ChatResponse(BaseModel):
    conversation_id: str
    agent: str
    answer: str
