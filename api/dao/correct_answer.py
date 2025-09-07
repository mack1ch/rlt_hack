from sqlalchemy import Column, String
from sqlalchemy.ext.asyncio import AsyncSession

from api.dao.Base import Base


class CorrectAnswer(Base):
    __tablename__ = 'correct_answers'
    user_id = Column(String, primary_key=True)
    chat_id = Column(String, primary_key=True)
    message_id = Column(String, primary_key=True)
    correct_answer = Column(String)


async def save_correct_answer_dao(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        correct_answer: str
):
    entity = CorrectAnswer(user_id=user_id, chat_id=chat_id, message_id=message_id, correct_answer=correct_answer)
    session.add(entity)