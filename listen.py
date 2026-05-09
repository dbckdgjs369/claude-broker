import asyncio
import websockets
import json
import sys
from datetime import datetime

# 버퍼링 없이 즉시 출력
sys.stdout.reconfigure(line_buffering=True)


async def listen(session_name: str):
    uri = f"ws://localhost:8765/ws/{session_name}"
    print(f"[{session_name}] 실시간 수신 대기 중... (Ctrl+C 로 종료)\n")
    async with websockets.connect(uri) as ws:
        while True:
            raw = await ws.recv()
            msg = json.loads(raw)
            ts = datetime.fromisoformat(msg["timestamp"]).strftime("%H:%M:%S")
            print(f"\n{'━'*50}")
            print(f"  [{ts}]  {msg['from']}  →  {session_name}")
            print(f"  {msg['message']}")
            print(f"{'━'*50}")
            print(f"  답장: /ask {msg['from']} <내용>\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python listen.py <세션명>")
        sys.exit(1)
    try:
        asyncio.run(listen(sys.argv[1]))
    except KeyboardInterrupt:
        print("\n수신 종료")
