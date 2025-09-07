import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional, List, Dict
from uuid import uuid4

from sqlalchemy import Column, String, DateTime, select, func, and_
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql import true

from api.dao.Base import Base
from api.dao.assistantRequest import AssistantRequest
from api.utils.convert_documents_from_ai_message import convert_documents_from_ai_message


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


async def get_question_stats(session: AsyncSession) -> Dict[str, List[Dict[str, Any]]]:
    q = aliased(Chat)
    a = aliased(Chat)
    ar = AssistantRequest

    first_answer_lateral = (
        select(a.message_text)
        .where(
            a.user_id == q.user_id,
            a.chat_id == q.chat_id,
            a.message_type == "answer",
            a.created_at >= q.created_at,
        )
        .order_by(a.created_at.asc())
        .limit(1)
        .lateral()
        .alias("first_answer")
    )

    ar_count = func.count(ar.chat_id)
    cluster_questions = func.count(q.message_id)
    correct_pct = func.coalesce(
        100.0 * ar_count / func.nullif(cluster_questions, 0),
        0.0,
    )

    stmt = (
        select(
            q.question_cluster.label("type"),
            func.count(q.message_id).label("mentionsCount"),

            func.coalesce(
                func.avg(func.length(func.coalesce(first_answer_lateral.c.message_text, ""))),
                0,
            ).label("avgAnswerLength"),
            correct_pct.label("correctPct"),
        )
        .select_from(q)
        .join(first_answer_lateral, true(), isouter=True)
        .join(
            ar.__table__,
            and_(ar.user_id == q.user_id, ar.chat_id == q.chat_id),
            isouter=True,
        )
        .where(
            q.message_type == "question",
            q.question_cluster.isnot(None),
        )
        .group_by(q.question_cluster)
        .order_by(q.question_cluster.asc())
    )

    result = await session.execute(stmt)
    rows = result.mappings().all()

    return {
        "items": [
            {
                "type": r["type"],
                "mentionsCount": int(r["mentionsCount"] or 0),
                "avgAnswerLength": float(r["avgAnswerLength"] or 0.0),
                "correctPct": int(r["correctPct"] or 0),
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


async def get_raw_messages_by_chat_and_author(
        session: AsyncSession,
        author_id: str,
        chat_id: str,
):
    stmt = select(Chat).where(Chat.user_id == author_id, Chat.chat_id == chat_id).order_by(Chat.created_at.asc())
    result = await session.execute(stmt)
    return result.scalars().all()


async def get_message_by_chat_and_author(
        session: AsyncSession,
        author_id: str,
        chat_id: str,
):
    res = await get_raw_messages_by_chat_and_author(session, author_id, chat_id)
    return format_chat_messages(res, author_id)[-1]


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


async def get_issue_stats_data(
        session: AsyncSession,
        author_id: str,
        chat_id: str,
):
    stmt = select(Chat).where(Chat.user_id == author_id, Chat.chat_id == chat_id)
    result = await session.execute(stmt)
    messages = result.scalars().all()
    return messages


async def get_unique_issue_chats(session: AsyncSession):
    stmt = (
        select(Chat.user_id, Chat.chat_id)
        .distinct()
    )

    result = await session.execute(stmt)
    return [
        {
            "user_id": user_id,
            "chat_id": chat_id,
        }
        for user_id, chat_id in result.all()
    ]


async def build_issue_sammary(session: AsyncSession, chat_info):
    res: list[Chat] = await get_raw_messages_by_chat_and_author(session, chat_info['user_id'], chat_info['chat_id'])
    grouping = []
    for r in res:
        if r.message_type == 'question' and r.message_sender == 'user':
            grouping.append({})
            grouping[-1]['id'] = r.message_id
            grouping[-1]['text'] = r.message_text
            grouping[-1]['isCorrect'] = True
            grouping[-1]['createdAt'] = r.created_at.isoformat()
        else:
            if r.message_sender == 'AI':
                grouping[-1]['aiAnswer'] = r.message_text
            else:
                grouping[-1]['userAnswer'] = r.message_text
            if r.attached_documents is not None:
                grouping[-1]['attachments'] = list(
                    map(
                        map_attachment,
                        r.attached_documents
                    )
                )
            if r.user_reaction == 'dislike':
                grouping[-1]['isCorrect'] = False
    return grouping


def map_attachment(x):
    is_pdf = "page" in x
    r = {
        "id": str(uuid4())
    }
    if is_pdf:
        r["type"] = "pdf"
        r["url"] = x["fileLink"]
        r["title"] = x["title"]
    else:
        r["type"] = "link"
        r["url"] = x["link"]
    return r


async def build_questions_count(session: AsyncSession, chat_info):
    user_id = chat_info['user_id']
    chat_id = chat_info['chat_id']
    created, updated = await get_min_and_max_created_date(session, user_id, chat_id)
    count = await get_messages_count(session, user_id, chat_id)
    return {
        "issueId": chat_id,
        "authorId": user_id,
        "createdAt": created,
        "updatedAt": updated,
        "messagesCount": count,
        "questions": await build_issue_sammary(session, chat_info),
    }


async def get_min_and_max_created_date(session: AsyncSession, user_id, chat_id):
    stmt = (select(func.min(Chat.created_at), func.max(Chat.created_at))
            .where(Chat.user_id == user_id, Chat.chat_id == chat_id))
    result = await session.execute(stmt)
    return result.one_or_none()


async def get_messages_count(session: AsyncSession, user_id, chat_id):
    stmt = select(func.count(Chat.message_id)).where(Chat.user_id == user_id, Chat.chat_id == chat_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()
