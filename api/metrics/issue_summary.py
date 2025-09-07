from datetime import datetime

from api.dao.chat import get_unique_issue_chats, build_issue_sammary, build_questions_count
from api.dao.engine import async_session_maker


async def get_issues_summary():
    async with async_session_maker() as session:
        unique_question_chats = await get_unique_issue_chats(session)
        return {
            "items": sum([await build_issue_sammary(session, i) for i in unique_question_chats], []),
            "generatedAt": datetime.now().isoformat()
        }


async def get_issues_questions_response():
    async with async_session_maker() as session:
        unique_question_chats = await get_unique_issue_chats(session)
        return {
            "items": [await build_questions_count(session, i) for i in unique_question_chats],
        }
