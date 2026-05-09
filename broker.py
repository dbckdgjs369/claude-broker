from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from collections import defaultdict
from datetime import datetime
import uuid
import json

app = FastAPI(title="Claude Session Broker")

sessions: dict[str, dict] = {}
inboxes: dict[str, list] = defaultdict(list)
ws_connections: dict[str, list[WebSocket]] = defaultdict(list)


class RegisterRequest(BaseModel):
    name: str
    project: str = ""


class SendRequest(BaseModel):
    from_session: str
    to_session: str
    message: str


@app.post("/register")
def register(req: RegisterRequest):
    sessions[req.name] = {
        "project": req.project,
        "registered_at": datetime.now().isoformat(),
    }
    return {"ok": True, "registered": req.name, "project": req.project}


@app.get("/sessions")
def list_sessions():
    ws_connected = {name for name, conns in ws_connections.items() if conns}
    result = []
    for k, v in sessions.items():
        result.append({"name": k, **v, "ws": k in ws_connected})
    return {"sessions": result}


@app.post("/send")
async def send(req: SendRequest):
    if req.to_session not in sessions:
        raise HTTPException(status_code=404, detail=f"세션 '{req.to_session}' 없음. /sessions 로 확인하세요.")
    msg = {
        "id": str(uuid.uuid4())[:8],
        "from": req.from_session,
        "message": req.message,
        "timestamp": datetime.now().isoformat(),
    }
    dead = []
    delivered = False
    for ws in ws_connections[req.to_session]:
        try:
            await ws.send_text(json.dumps(msg, ensure_ascii=False))
            delivered = True
        except Exception:
            dead.append(ws)
    for ws in dead:
        ws_connections[req.to_session].remove(ws)

    if not delivered:
        inboxes[req.to_session].append(msg)

    return {"ok": True, "msg_id": msg["id"], "realtime": delivered}


@app.get("/inbox/{name}")
def inbox(name: str):
    # consume=false이면 읽어도 삭제 안 함 (디버깅용)
    msgs = inboxes.pop(name, [])
    return {"count": len(msgs), "messages": msgs}


@app.get("/peek/{name}")
def peek(name: str):
    # 삭제하지 않고 조회만
    msgs = inboxes.get(name, [])
    return {"count": len(msgs), "messages": msgs}


@app.websocket("/ws/{session_name}")
async def websocket_endpoint(websocket: WebSocket, session_name: str):
    await websocket.accept()
    ws_connections[session_name].append(websocket)
    # 연결 직후 밀린 inbox 전송
    if inboxes[session_name]:
        pending = inboxes.pop(session_name)
        for msg in pending:
            await websocket.send_text(json.dumps(msg, ensure_ascii=False))
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        if websocket in ws_connections[session_name]:
            ws_connections[session_name].remove(websocket)


@app.delete("/sessions/{name}")
def unregister(name: str):
    sessions.pop(name, None)
    inboxes.pop(name, None)
    return {"ok": True, "unregistered": name}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8765, reload=False)
