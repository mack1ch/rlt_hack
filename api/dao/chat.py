import uuid
from datetime import datetime
from collections import defaultdict

from sqlalchemy import Column, String, DateTime, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession

from api.dao.Base import Base


class Chat(Base):
    __tablename__ = 'chat'
    user_id = Column(String, primary_key=True)
    chat_id = Column(String, primary_key=True)
    message_id = Column(String, primary_key=True)
    message_type = Column(String)
    message_sender = Column(String)
    message_text = Column(String)
    attached_documents = Column(JSONB)
    created_at = Column(DateTime)


async def is_chat_exists(session: AsyncSession, user_id: str, chat_id: str) -> bool:
    stmt = select(Chat).where(Chat.user_id == user_id, Chat.chat_id == chat_id)
    result = await session.execute(stmt)
    chat = result.scalar_one_or_none()
    return chat is not None


async def save_client_chat_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        message_text: str,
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


async def save_bot_chat_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str
) -> str:
    new_message_id = str(uuid.uuid4())
    print(new_message_id)
    chat = Chat(
        user_id=user_id,
        chat_id=chat_id,
        message_id=new_message_id,
        message_text="",
        message_type="answer",
        message_sender="AI",
        created_at=datetime.utcnow()
    )
    session.add(chat)
    return new_message_id


async def get_message_created_at(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str
):
    stmt = select(Chat.created_at).where(
        Chat.user_id == user_id,
        Chat.chat_id == chat_id,
        Chat.message_id == message_id
    )
    result = await session.execute(stmt)
    created_at = result.scalar_one_or_none()
    return str(created_at.isoformat()) if created_at else None


async def append_text_to_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        new_text: str
) -> bool:
    stmt = select(Chat).where(
        Chat.user_id == user_id,
        Chat.chat_id == chat_id,
        Chat.message_id == message_id
    )
    result = await session.execute(stmt)
    chat = result.scalar_one_or_none()

    if chat is None:
        return False

    # Добавляем новый текст
    if chat.message_text:
        chat.message_text += new_text
    else:
        chat.message_text = new_text

    session.add(chat)
    return True


async def get_messages_by_author(session: AsyncSession, author_id: str):
    stmt = select(Chat).where(Chat.user_id == author_id).order_by(Chat.created_at.asc())
    result = await session.execute(stmt)
    messages = result.scalars().all()
    grouped = defaultdict(list)
    for message in messages:
        grouped[message.chat_id].append(message)
    return [
        {
            "issueId": chat_id,
            "authorId": author_id,
            "messages": [
                {
                    "text": message.message_text,
                    "id": message.message_id,
                    "documents": [],
                    "createdAt": message.created_at.isoformat(),
                    "issueId": message.chat_id,
                    "authorId": message.user_id,
                    "role": message.message_sender,
                } for message in messages
            ]
        }
        for chat_id, messages in grouped.items()
    ]
    # return [
    #     {
    #         "id": msg.message_id,
    #         "text": msg.message_text,
    #         "authorId": msg.user_id,
    #         "issueId": msg.chat_id,
    #         "createdAt": msg.created_at.isoformat() if isinstance(msg.created_at, datetime) else None,
    #     }
    #     for msg in messages
    # ]
