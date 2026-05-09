import asyncio
import json
import os
import urllib.request
import urllib.error
import websockets
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types

BROKER_URL = "http://localhost:8765"

_my_session: str | None = None

server = Server("claude-peer")


def broker(method: str, path: str, data: dict | None = None) -> dict:
    url = f"{BROKER_URL}{path}"
    body = json.dumps(data, ensure_ascii=False).encode() if data else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()}
    except Exception as e:
        return {"error": f"브로커 연결 실패: {e}"}


def format_messages(messages: list, my_name: str) -> str:
    lines = []
    for msg in messages:
        lines.append(f"[{msg['timestamp'][11:19]}] {msg['from']} → {my_name}")
        lines.append(f"  {msg['message']}")
    return "\n".join(lines)


@server.list_tools()
async def list_tools():
    return [
        types.Tool(
            name="register_session",
            description="이 세션을 브로커에 등록한다. 세션 이름과 프로젝트명을 지정한다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "세션 이름 (예: A, payment-service)"},
                    "project": {"type": "string", "description": "프로젝트 이름 (선택)"},
                },
                "required": ["name"],
            },
        ),
        types.Tool(
            name="send_message",
            description="다른 세션에게 메시지를 보낸다. 답변을 기다리지 않는다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "받는 세션 이름"},
                    "message": {"type": "string", "description": "보낼 메시지 내용"},
                },
                "required": ["to", "message"],
            },
        ),
        types.Tool(
            name="send_and_wait",
            description="메시지를 보내고 상대방의 답변이 올 때까지 기다린다. 협업 시 기본으로 사용한다.",
            inputSchema={
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "받는 세션 이름"},
                    "message": {"type": "string", "description": "보낼 메시지 내용"},
                    "timeout": {"type": "integer", "description": "최대 대기 시간(초), 기본 120"},
                },
                "required": ["to", "message"],
            },
        ),
        types.Tool(
            name="check_inbox",
            description="내 받은 메시지를 확인한다. 읽은 메시지는 삭제된다.",
            inputSchema={"type": "object", "properties": {}},
        ),
        types.Tool(
            name="list_sessions",
            description="현재 브로커에 등록된 세션 목록과 온라인 상태를 확인한다.",
            inputSchema={"type": "object", "properties": {}},
        ),
        types.Tool(
            name="leave_session",
            description="브로커에서 현재 세션 등록을 해제한다.",
            inputSchema={"type": "object", "properties": {}},
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict):
    global _my_session

    if name == "register_session":
        session_name = arguments["name"]
        project = arguments.get("project", "")
        result = broker("POST", "/register", {"name": session_name, "project": project})
        if "error" not in result:
            _my_session = session_name
            tkey = os.environ.get("TERM_SESSION_ID", "")[:8]
            if tkey:
                with open(f"/tmp/claude-peer-name-{tkey}", "w") as f:
                    f.write(session_name)
        sessions = broker("GET", "/sessions")
        return [types.TextContent(type="text", text=json.dumps(
            {"registered": session_name, "sessions": sessions.get("sessions", [])},
            ensure_ascii=False, indent=2
        ))]

    if name == "list_sessions":
        result = broker("GET", "/sessions")
        lines = []
        for s in result.get("sessions", []):
            ws = "WS연결중" if s.get("ws") else "등록됨"
            lines.append(f"  {s['name']} ({s.get('project','')}) [{ws}]")
        text = "접속 중인 세션:\n" + "\n".join(lines) if lines else "등록된 세션 없음"
        return [types.TextContent(type="text", text=text)]

    if _my_session is None:
        return [types.TextContent(type="text", text='{"error": "먼저 register_session으로 세션을 등록하세요."}')]

    if name == "send_message":
        result = broker("POST", "/send", {
            "from_session": _my_session,
            "to_session": arguments["to"],
            "message": arguments["message"],
        })
        return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    if name == "send_and_wait":
        timeout = arguments.get("timeout", 120)
        uri = f"ws://localhost:8765/ws/{_my_session}"
        try:
            async with websockets.connect(uri) as ws:
                # WebSocket 연결 후 메시지 전송
                broker("POST", "/send", {
                    "from_session": _my_session,
                    "to_session": arguments["to"],
                    "message": arguments["message"],
                })
                # 답장을 WebSocket으로 대기
                raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                msg = json.loads(raw)
                return [types.TextContent(type="text", text=format_messages([msg], _my_session))]
        except asyncio.TimeoutError:
            return [types.TextContent(type="text", text=f"{timeout}초 동안 답장이 없었습니다.")]
        except Exception as e:
            return [types.TextContent(type="text", text=f"WebSocket 연결 실패: {e}")]

    if name == "check_inbox":
        result = broker("GET", f"/inbox/{_my_session}")
        messages = result.get("messages", [])
        if not messages:
            return [types.TextContent(type="text", text="받은 메시지가 없습니다.")]
        return [types.TextContent(type="text", text=format_messages(messages, _my_session))]

    if name == "leave_session":
        result = broker("DELETE", f"/sessions/{_my_session}")
        _my_session = None
        return [types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False, indent=2))]

    return [types.TextContent(type="text", text='{"error": "알 수 없는 도구"}')]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
