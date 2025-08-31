from fastapi import FastAPI, HTTPException

app = FastAPI()


@app.get("/health", tags=["debug"])
def health_check():
    try:
        return True
    except Exception as exc:
        raise HTTPException(500, detail=str(exc))


@app.get("/hello")
def hello_world():
    return {"hello": "world"}
