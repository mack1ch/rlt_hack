import asyncio
import json

import socketio
import websockets
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api.dao.assistantRequest import add_assistant_request, get_active_assistant_requests, delete_assistant_request
from api.dao.chat import save_bot_chat_message, append_to_message, \
    get_message_created_at, get_messages_by_author, save_chat_message, get_message_by_chat_and_author, \
    append_document_to_message, update_user_reaction, get_question_stats
from api.dao.correct_answer import save_correct_answer_dao
from api.dao.engine import async_session_maker
from api.dto.CorrectAnswerDto import CorrectAnswerDto
from api.dto.MessageRateDto import MessageRateDto
from api.metrics.issue_summary import get_issues_summary, get_issues_questions_response

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
app = FastAPI()
socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001", "http://localhost", "https://helper-modal-frontend.vercel.app",
                   "http://localhost:3000", "https://helper-operator-frontend.vercel.app",
                   "https://helper-modal.vercel.app"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    try:
        return True
    except Exception as exc:
        raise HTTPException(500, detail=str(exc))


@app.get("/hello")
def hello_world():
    return {"hello": "world"}


@sio.on("joinRoom")
async def join_room(sid, data):
    print('joinRoom', json.dumps(data))
    user_id = data[0]
    await sio.enter_room(sid, user_id)


@sio.on("leaveRoom")
async def leave_room(sid, data):
    print('leaveRoom', json.dumps(data))
    user_id = data[0]
    await sio.leave_room(sid, user_id)


@sio.on("joinRoomSupport")
async def join_room_assistant(sid, data):
    print("assistant join")
    await sio.enter_room(sid, 'support')
    async with async_session_maker() as session:
        for assistant_request in await get_active_assistant_requests(session):
            await ping_assistant_required(
                assistant_request.user_id,
                assistant_request.chat_id,
                to=sid,
            )


@sio.on("sendMessage")
async def send_message(sid, data):
    async with async_session_maker() as session:
        created_at = await save_chat_message(
            session,
            user_id=data['authorId'],
            chat_id=data['issueId'],
            message_id=data['messageId'],
            message_text=data['text'],
            role=data['role'],
        )
        await session.commit()
    await sio.emit(
        "messageTextPart",
        {
            "text": data['text'],
            "id": data['messageId'],
            "documents": [],
            "createdAt": created_at,
            "issueId": data['issueId'],
            "authorId": data['authorId'],
            "role": data['role'],
        },
        room=data['authorId'],
    )

    async def sendMessageParts():
        message_id = None
        async with async_session_maker() as localSession:
            message_id = await save_bot_chat_message(
                localSession,
                user_id=data['authorId'],
                chat_id=data['issueId'],
            )
            ai_created_at = await get_message_created_at(
                localSession,
                user_id=data['authorId'],
                chat_id=data['issueId'],
                message_id=message_id,
            )
            await localSession.commit()
        async with websockets.connect("ws://188.225.34.42:8881/chat_stream") as ws:
            await ws.send(
                json.dumps(
                    {
                        "question": data['text'],
                        "is_short": data['isShortAnswer'],
                    }
                )
            )
            is_documents_sent = False
            is_cluster_saved = False
            async for message in ws:
                try:
                    print(message)
                    ai_answer = json.loads(message)
                    if not is_documents_sent:
                        is_documents_sent = True
                        async with async_session_maker() as localSession:
                            documents = await append_document_to_message(
                                localSession,
                                user_id=data['authorId'],
                                chat_id=data['issueId'],
                                message_id=message_id,
                                ai_message=ai_answer,
                            )
                            await sio.emit(
                                "messageTextPart",
                                {
                                    "text": "",
                                    "id": message_id,
                                    "documents": documents,
                                    "createdAt": ai_created_at[-1],
                                    "issueId": data['issueId'],
                                    "authorId": data['authorId'],
                                    "role": "AI",
                                },
                                room=data['authorId'],
                            )
                            await localSession.commit()
                        pass
                    if not is_cluster_saved:
                        is_cluster_saved = True
                        async with async_session_maker() as localSession:
                            await append_to_message(
                                localSession,
                                user_id=data['authorId'],
                                chat_id=data['issueId'],
                                message_id=data['messageId'],
                                question_cluster=ai_answer['metadata']['cluster'],
                            )
                            await localSession.commit()
                        pass
                    if ai_answer['event'] == '[END]':
                        break
                    if ai_answer['event'] == '[OPERATOR]':
                        await add_and_ping_assistant_request(
                            user_id=data['authorId'],
                            chat_id=data['issueId'],
                        )
                    await sio.emit(
                        "messageTextPart",
                        {
                            "text": ai_answer["event"],
                            "id": message_id,
                            "documents": [],
                            "createdAt": ai_created_at[-1],
                            "issueId": data['issueId'],
                            "authorId": data['authorId'],
                            "role": "AI",
                        },
                        room=data['authorId'],
                    )
                    async with async_session_maker() as localSession:
                        await append_to_message(
                            localSession,
                            user_id=data['authorId'],
                            chat_id=data['issueId'],
                            message_id=message_id,
                            new_text=ai_answer['event'],
                        )
                        await localSession.commit()
                except json.JSONDecodeError:
                    print(f"json parse error: {message}")

    if 'user' == data['role']:
        asyncio.create_task(sendMessageParts())


@app.get("/issues")
async def get_issues(authorId: str = Query(description="ID автора")):
    async with async_session_maker() as session:
        return await get_messages_by_author(session, authorId)


@app.get("/add_new_assistant_request")
async def add_new_assistant_request(
        authorId: str = Query(description="ID автора"),
        issueId: str = Query(description="Id вопроса")
):
    await add_and_ping_assistant_request(chat_id=issueId, user_id=authorId)


async def add_and_ping_assistant_request(chat_id, user_id):
    async with async_session_maker() as session:
        await add_assistant_request(
            session,
            user_id,
            chat_id,
        )
        await ping_assistant_required(
            user_id,
            chat_id,
            room='support'
        )
        await session.commit()


async def ping_assistant_required(user_id, chat_id, to=None, room=None):
    await sio.emit(
        'getIssue',
        {'authorId': user_id, 'issueId': chat_id},
        to=to,
        room=room,
    )


@app.get("/chat_history")
async def chat_history(
        authorId: str = Query(description="ID автора"),
        issueId: str = Query(description="Id вопроса")
):
    async with async_session_maker() as session:
        return await get_message_by_chat_and_author(session, authorId, issueId)


@app.delete("/delete_assistant_request")
async def add_new_assistant_request(
        authorId: str = Query(description="ID автора"),
        issueId: str = Query(description="Id вопроса")
):
    async with async_session_maker() as session:
        await delete_assistant_request(session, authorId, issueId)
        await session.commit()


@app.post("/message/rate")
async def rate_message(
        body: MessageRateDto
):
    async with async_session_maker() as session:
        await update_user_reaction(
            session,
            body.authorId,
            body.issueId,
            body.messageId,
            body.userReaction,
        )
        await session.commit()


@app.get("/clusters_statistic")
async def clusters_statistic():
    async with async_session_maker() as session:
        stats = await get_question_stats(session)
    return stats


@app.get("/get_issue_summary")
async def get_issue_summary():
    return await get_issues_summary()


@app.get("/get_question_summary")
async def get_question_summary():
    return await get_issues_questions_response()


@app.post("/save_correct_answer")
async def save_correct_answer(
        body: CorrectAnswerDto
):
    async with async_session_maker() as session:
        await save_correct_answer_dao(session, body.authorId, body.issueId, body.messageId, body.correctAnswer)
        await session.commit()
