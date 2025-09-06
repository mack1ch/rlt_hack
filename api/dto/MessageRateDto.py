from typing import Optional

from pydantic import BaseModel


class MessageRateDto(BaseModel):
    messageId: str
    issueId: str
    authorId: str
    userReaction: Optional[str] = None
