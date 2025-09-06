from typing import List

from sqlalchemy import Column, String, select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from api.dao.Base import Base


class AssistantRequest(Base):
    __tablename__ = 'assistant_request'
    user_id = Column(String, primary_key=True)
    chat_id = Column(String, primary_key=True)


async def add_assistant_request(session: AsyncSession, user_id: str, chat_id: str):
    session.add(AssistantRequest(user_id=user_id, chat_id=chat_id))


async def get_active_assistant_requests(session: AsyncSession) -> List[AssistantRequest]:
    query = select(AssistantRequest)
    result = await session.execute(query)
    return list(result.scalars().all())


async def delete_assistant_request(session: AsyncSession, user_id: str, chat_id: str):
    query = delete(AssistantRequest).where(AssistantRequest.user_id == user_id, chat_id == chat_id)
    await session.execute(query)
