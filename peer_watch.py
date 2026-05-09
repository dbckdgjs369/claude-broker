#!/usr/bin/env python3
"""
asyncRewake 훅용 스크립트.
WebSocket으로 브로커에 연결해 메시지를 기다린다.
메시지가 도착하면 내용을 출력하고 exit 2로 Claude를 깨운다.
lock 파일로 중복 실행을 방지한다.
"""
import asyncio
import fcntl
import json
import os
import sys
import websockets

TIMEOUT = 300  # 5분


async def watch(session_name: str):
    uri = f"ws://localhost:8765/ws/{session_name}"
    try:
        async with websockets.connect(uri, open_timeout=3) as ws:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=TIMEOUT)
                msg = json.loads(raw)
                with open("/tmp/claude-peer-msg.json", "w") as f:
                    json.dump({"session": session_name, "msg": msg}, f, ensure_ascii=False)
                sender = msg.get("from", "unknown") if isinstance(msg, dict) else "unknown"
                content = msg.get("message", "") if isinstance(msg, dict) else str(msg)
                print(f"[{sender} → {session_name}]: {content}", flush=True)
                sys.exit(2)
            except asyncio.TimeoutError:
                sys.exit(0)
    except Exception:
        sys.exit(0)


if __name__ == "__main__":
    tkey = os.environ.get("TERM_SESSION_ID", "")[:8]
    name_file = f"/tmp/claude-peer-name-{tkey}"
    try:
        session_name = open(name_file).read().strip()
    except FileNotFoundError:
        sys.exit(0)

    # 중복 실행 방지
    lock_path = f"/tmp/claude-peer-watch-{session_name}.lock"
    lock_fd = open(lock_path, "w")
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(0)  # 이미 실행 중

    try:
        asyncio.run(watch(session_name))
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        lock_fd.close()
