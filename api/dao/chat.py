import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional, List, Dict

from sqlalchemy import Column, String, DateTime, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import Column, String, DateTime, select, func, case, and_

from api.dao.Base import Base
from api.utils.convert_documents_from_ai_message import convert_documents_from_ai_message
from api.dao.assistantRequest import AssistantRequest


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
    question_cluster = Column(String)
    user_reaction = Column(String)


async def get_question_stats(session: AsyncSession) -> List[Dict[str, Any]]:
    c = Chat
    a = AssistantRequest

    # LEFT JOIN assistant_request по (user_id, chat_id)
    join_stmt = c.__table__.outerjoin(
        a.__table__,
        and_(c.user_id == a.user_id, c.chat_id == a.chat_id)
    )

    mentions_count = func.count()
    avg_answer_len = func.avg(
        case(
            (c.message_type == 'answer', func.length(func.coalesce(c.message_text, ''))),
            else_=None
        )
    )
    correct_count = func.sum(
        case(
            (and_(c.message_type == 'answer', a.chat_id.is_(None)), 1),
            else_=0
        )
    )

    stmt = (
        select(
            c.question_cluster.label("type"),
            mentions_count.label("mentionsCount"),
            func.coalesce(avg_answer_len, 0).label("avgAnswerLength"),
            func.coalesce(correct_count, 0).label("correctPct"),
        )
        .select_from(join_stmt)
        .where(c.question_cluster.isnot(None))
        .group_by(c.question_cluster)
        .order_by(c.question_cluster.asc())
    )

    result = await session.execute(stmt)
    rows = result.mappings().all()

    return {
        "items":
            [
            {
                "type": r["type"],
                "mentionsCount": int(r["mentionsCount"]) if r["mentionsCount"] is not None else 0,
                "avgAnswerLength": float(r["avgAnswerLength"]) if r["avgAnswerLength"] is not None else 0.0,
                "correctPct": int(r["correctPct"]) if r["correctPct"] is not None else 0,
            }
            for r in rows
            ]
    }


async def is_chat_exists(session: AsyncSession, user_id: str, chat_id: str) -> bool:
    stmt = select(Chat).where(Chat.user_id == user_id, Chat.chat_id == chat_id)
    result = await session.execute(stmt)
    chat = result.scalar_one_or_none()
    return chat is not None


async def save_chat_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        message_text: str,
        role: str,
):
    created_at = datetime.utcnow()
    chat = Chat(
        user_id=user_id,
        chat_id=chat_id,
        message_id=message_id,
        message_text=message_text,
        message_type="question",
        message_sender=role,
        created_at=created_at,
    )
    session.add(chat)
    return created_at.isoformat()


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


async def append_to_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        new_text: str = None,
        documents: Any = None,
        question_cluster: str = None,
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

    print("documents", documents, documents is not None)

    if documents is not None:
        chat.attached_documents = documents

    if question_cluster is not None:
        chat.question_cluster = question_cluster

    if new_text is not None:
        if chat.message_text:
            chat.message_text += new_text
        else:
            chat.message_text = new_text

    session.add(chat)
    return True


async def append_document_to_message(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        ai_message: Any
):
    converted_documents = convert_documents_from_ai_message(ai_message)
    print(converted_documents)
    await append_to_message(
        session,
        user_id,
        chat_id,
        message_id,
        "",
        converted_documents,
    )
    return converted_documents


def format_chat_messages(messages, author_id: str):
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
                    "createdAt": message.created_at.isoformat(),
                    "issueId": message.chat_id,
                    "authorId": message.user_id,
                    "role": message.message_sender,
                    "documents": message.attached_documents,
                    "userReaction": message.user_reaction,
                } for message in messages
            ],
        }
        for chat_id, messages in grouped.items()
    ]


async def get_messages_by_author(session: AsyncSession, author_id: str):
    stmt = select(Chat).where(Chat.user_id == author_id).order_by(Chat.created_at.asc())
    result = await session.execute(stmt)
    messages = result.scalars().all()
    return format_chat_messages(messages, author_id)


async def get_message_by_chat_and_author(
        session: AsyncSession,
        author_id: str,
        chat_id: str,
):
    stmt = select(Chat).where(Chat.user_id == author_id, Chat.chat_id == chat_id).order_by(Chat.created_at.asc())
    result = await session.execute(stmt)
    return format_chat_messages(result.scalars().all(), author_id)[-1]


async def update_user_reaction(
        session: AsyncSession,
        user_id: str,
        chat_id: str,
        message_id: str,
        user_reaction: Optional[str],
):
    request = select(Chat).where(Chat.user_id == user_id, Chat.chat_id == chat_id, Chat.message_id == message_id)
    result = await session.execute(request)
    chat = result.scalar_one_or_none()
    if chat is None:
        return False
    chat.user_reaction = user_reaction
    session.add(chat)
