from datetime import datetime

from sqlalchemy import Column, String, DateTime, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from api.dao.Base import Base


class Chat(Base):
    __tablename__ = 'chat'
    user_id = Column(String, primary_key=True)
    chat_id = Column(String, primary_key=True)
    message_id = Column(String)
    message_type = Column(String)
    message_sender = Column(String)
    message_text = Column(String)
    attached_documents = Column(JSONB)
    created_at = Column(DateTime)


async def is_chat_exists(session:AsyncSession, user_id:str, chat_id:str) -> bool:
    stmt = select(Chat).where(Chat.user_id == user_id, Chat.chat_id == chat_id)
    result = await session.execute(stmt)
    chat = result.scalar_one_or_none()
    return chat is not None

async def save_client_chat_message(
        session:AsyncSession,
        user_id:str,
        chat_id:str,
        message_id:str,
        message_text:str,
):
    chat = Chat(
        user_id=user_id,
        chat_id=chat_id,
        message_id=message_id,
        message_text=message_text,
        message_type="question",
        message_sender="user",
        created_at=datetime.utcnow()
    )
    session.add(chat)