import uuid
from time import sleep

from fastapi import APIRouter
from starlette.websockets import WebSocket, WebSocketDisconnect
from websockets import connect

from api.dao.chat import is_chat_exists, save_client_chat_message
from api.dao.engine import get_db, async_session_maker
from api.utils.split import split_string_randomly
from asyncio import sleep

websocket_router = APIRouter()


@websocket_router.websocket("/ws")
async def user_ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    async with async_session_maker() as session:
        try:
            while True:
                data = await websocket.receive_json()
                print(data)
                # data = await websocket.receive_json()
                # if "type" not in data.keys():
                #     await websocket.send_json({"error": "no field 'type' in message"})
                #     continue
                # message_type = data["type"]
                # if message_type == "sendMessage":
                #     await save_client_chat_message(
                #         session,
                #         user_id=data["authorId"],
                #         chat_id=data["issueId"],
                #         message_id=str(uuid.uuid4()),
                #         message_text=data["text"],
                #     )
                #     message_text = data["text"]
                #     message_parts = split_string_randomly(message_text)
                #     # create new message
                #     for message_part in message_parts:
                #         await websocket.send_json({
                #             "type": "messageTextPart",
                #             "text": message_part
                #         })
                #         await sleep(1)
                #     # append into message
                #     # await websocket.send_json(data)
                # else:
                #     await websocket.send_json({"error": "unknown message field 'type'"})
        except WebSocketDisconnect as e:
            print(f"exception handled {e}")
            pass
        except Exception as e:
            print(f"exception handled {e}")
            await websocket.close()
        await session.commit()
