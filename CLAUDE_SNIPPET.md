# 세션 간 협업 (Claude Broker)

브로커 서버(localhost:8765)를 통해 다른 프로젝트 전문 세션에게 질문하거나 답변할 수 있다.

## 세션 시작 시 등록

```bash
curl -s -X POST localhost:8765/register \
  -H "Content-Type: application/json" \
  -d '{"name":"<세션명>","project":"<프로젝트명>"}'
```

## 현재 접속 중인 세션 확인

```bash
curl -s localhost:8765/sessions | python3 -m json.tool
```

## 다른 세션에게 질문 보내기

```bash
curl -s -X POST localhost:8765/send \
  -H "Content-Type: application/json" \
  -d '{"from_session":"<내세션명>","to_session":"<상대세션명>","message":"<질문내용>"}'
```

## 내 받은 메시지 확인 (읽으면 자동 삭제)

```bash
curl -s localhost:8765/inbox/<내세션명> | python3 -m json.tool
```

## 협업 흐름

1. 작업 중 다른 프로젝트의 정보가 필요하면 `/send` 로 질문
2. 상대 세션은 주기적으로 `/inbox` 를 확인하고, 자신의 코드베이스를 참고해 답변
3. 답변이 오면 `/inbox` 로 수신 후 작업에 반영
