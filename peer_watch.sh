#!/bin/bash
# asyncRewake 훅용 스크립트
# 메시지가 도착하면 exit 2로 Claude를 깨운다

TKEY=${TERM_SESSION_ID:0:8}
MY=$(cat /tmp/claude-peer-name-$TKEY 2>/dev/null)
[ -z "$MY" ] && exit 0  # 등록된 세션 없으면 조용히 종료

RESULT=$(curl -s "localhost:8765/peek/$MY" 2>/dev/null)
[ -z "$RESULT" ] && exit 0

COUNT=$(echo "$RESULT" | python3 -c "import sys,json; print(json.load(sys.stdin).get('count',0))" 2>/dev/null)
[ "$COUNT" -gt "0" ] || exit 0

# 메시지 내용 출력 (rewakeMessage로 Claude에게 전달됨)
echo "[$MY] 새 메시지 ${COUNT}건 도착:"
echo "$RESULT" | python3 -c "
import sys, json
data = json.load(sys.stdin)
for msg in data.get('messages', []):
    print(f\"  {msg['from']} → {msg['message']}\")
"
exit 2  # Claude 세션 깨우기
