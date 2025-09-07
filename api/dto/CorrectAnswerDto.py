from typing import Optional

from pydantic import BaseModel


class CorrectAnswerDto(BaseModel):
    messageId: str
    issueId: str
    authorId: str
    correctAnswer: str
