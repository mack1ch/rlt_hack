import json

import socketio
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
app = FastAPI()
socket_app = socketio.ASGIApp(sio, other_asgi_app=app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001"],  # или конкретные домены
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


@sio.event
async def joinRoom(sid, data):
    print(json.dumps(data))
    await sio.emit("joined", {"room": "aboba"}, to=sid)
