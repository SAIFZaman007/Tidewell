"""Public chat requests and responses."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=1000)


class ChatResponse(BaseModel):
    conversation_id: str
    # None while office staff have taken over: they answer in the same chat.
    reply: str | None
    with_staff: bool = False


class ChatMessage(BaseModel):
    """A message as the customer sees it ("staff" = the Tidewell office)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    created_at: datetime


class ChatUpdates(BaseModel):
    messages: list[ChatMessage]
    with_staff: bool
