import asyncio
import json
import uuid
from asyncio import sleep
from random import uniform

import socketio
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from api.dao.chat import save_client_chat_message, save_bot_chat_message, append_text_to_message, \
    get_message_created_at, get_messages_by_author
from api.dao.engine import async_session_maker
from api.utils.split import split_string_randomly

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
app = FastAPI()
socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001", "http://localhost", "*"],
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


@sio.on("sendMessage")
async def send_message(sid, data):
    print(json.dumps(data))
    async with async_session_maker() as session:
        await save_client_chat_message(
            session,
            user_id=data['authorId'],
            chat_id=data['issueId'],
            message_id=data['messageId'],
            message_text=data['text'],
        )
        await session.commit()

    async def sendMessageParts():
        message_id = None
        async with async_session_maker() as localSession:
            message_id = await save_bot_chat_message(
                localSession,
                user_id=data['authorId'],
                chat_id=data['issueId'],
            )
            await localSession.commit()
        for i in split_string_randomly(data['text']):
            await sleep(uniform(0.2, 1.0))
            created_at = await get_message_created_at(
                localSession,
                user_id=data['authorId'],
                chat_id=data['issueId'],
                message_id=message_id,
            ),
            await sio.emit(
                "messageTextPart",
                {
                    "text": i,
                    "id": message_id,
                    "documents": [],
                    "createdAt": created_at[-1],
                    "issueId": data['issueId'],
                    "authorId": data['authorId'],
                    "role": "AI"
                },
                room=data['authorId'],
            )
            async with async_session_maker() as localSession:
                await append_text_to_message(
                    localSession,
                    user_id=data['authorId'],
                    chat_id=data['issueId'],
                    message_id=message_id,
                    new_text=i,
                )
                await localSession.commit()
        # async with async_session_maker() as localSession:
        #     await sio.emit(
        #         'receiveMessage',
        #         {
        #             'id': message_id,
        #             'text': data['text'],
        #             'authorId': data['authorId'],
        #             'issueId': data['issueId'],
        #             'createdAt': await get_message_created_at(
        #                 localSession,
        #                 user_id=data['authorId'],
        #                 chat_id=data['issueId'],
        #                 message_id=message_id,
        #             ),
        #             'documents': []
        #         },
        #         room=data['authorId'],
        #     )
        #     await localSession.commit()

    asyncio.create_task(sendMessageParts())


@app.get("/issues")
async def get_issues(authorId: str = Query(description="ID автора")):
    async with async_session_maker() as session:
        return await get_messages_by_author(session, authorId)
