from fastapi import FastAPI, HTTPException

from api.routers.websocket import websocket_router

app = FastAPI()


@app.get("/health")
def health_check():
    try:
        return True
    except Exception as exc:
        raise HTTPException(500, detail=str(exc))


@app.get("/hello")
def hello_world():
    return {"hello": "world"}

app.include_router(websocket_router)
