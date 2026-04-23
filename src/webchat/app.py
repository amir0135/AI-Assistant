import os
import httpx
from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI()

ORCHESTRATOR_URL = os.environ.get("ORCHESTRATOR_URL", "http://localhost:8088")
TOOLS_URL = os.environ.get("TOOLS_URL", "http://localhost:8000")


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("static/index.html") as f:
        return f.read()


@app.post("/api/chat")
async def chat(request: Request):
    body = await request.json()
    user_message = body.get("message", "")

    payload = {
        "input": [
            {
                "type": "message",
                "role": "user",
                "content": [{"type": "input_text", "text": user_message}],
            }
        ],
        "stream": False,
    }

    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            f"{ORCHESTRATOR_URL}/responses",
            json=payload,
        )
        data = resp.json()

    # Extract the assistant's text reply and tool calls
    output = data.get("output", [])
    reply_text = ""
    tool_calls = []
    for item in output:
        if item.get("type") == "function_call":
            tool_calls.append(item.get("name", ""))
        for c in item.get("content", []):
            text = c.get("text", "")
            if text:
                reply_text = text

    return {
        "reply": reply_text,
        "tools_used": tool_calls,
        "status": data.get("status", "unknown"),
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/api/upload")
async def upload(files: list[UploadFile] = File(...)):
    """Proxy upload to the tools service /upload endpoint."""
    form_files = []
    for uf in files:
        data = await uf.read()
        form_files.append(
            (
                "files",
                (uf.filename, data, uf.content_type or "application/octet-stream"),
            )
        )
    async with httpx.AsyncClient(timeout=300) as client:
        try:
            resp = await client.post(f"{TOOLS_URL}/upload", files=form_files)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"upload proxy failed: {e}")
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)
    return resp.json()


@app.get("/api/uploads")
async def list_uploads():
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(f"{TOOLS_URL}/upload/list")
    return resp.json()


app.mount("/static", StaticFiles(directory="static"), name="static")
