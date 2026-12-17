"""Claude API 부르기. LLM 은 backend/app/agent/ 안에서만 부른다 (CLAUDE.md).

키가 없거나, 오늘 한도를 넘었거나, 오류·시간 초과가 나면 None 을 돌려준다.
그러면 챗봇은 규칙과 정해 둔 문장으로 답한다. 그래서 AI 가 멈춰도 챗봇은 멈추지 않는다.
"""

import base64
import json
import logging
import os
import threading
from datetime import date
from functools import lru_cache
from pathlib import Path

import anthropic
import httpx2

DEFAULT_MODEL = "claude-haiku-5-5"
TIMEOUT_SECONDS = 15
MAX_TOKENS = 2000           # 생각하는 토큰까지 합친 상한
SESSION_DAILY_LIMIT = 60    # 대화 하나가 하루에 AI 를 부를 수 있는 횟수
TOTAL_DAILY_LIMIT = 2000    # 서비스 전체가 하루에 AI 를 부를 수 있는 횟수

log = logging.getLogger("uvicorn.error")
_lock = threading.Lock()
_calls = {"day": None, "total": 0, "sessions": {}}  # 서버를 다시 켜면 0 부터 센다


def load_prompt(name):
    return (Path(__file__).parent / "prompts" / name).read_text(encoding="utf-8")


@lru_cache(maxsize=1)
def _client(api_key):
    # 손님이 다음 말을 쓰는 동안 연결을 끊지 않고 둔다. 매번 새로 연결하면 1~5초가 더 걸릴 수 있다
    http = anthropic.DefaultHttpxClient(limits=httpx2.Limits(keepalive_expiry=120))
    return anthropic.Anthropic(api_key=api_key, timeout=TIMEOUT_SECONDS, max_retries=0, http_client=http)


def _take_turn(session_id):
    """오늘 한도 안이면 한 번 세고 True."""
    with _lock:
        today = date.today()
        if _calls["day"] != today:
            _calls.update(day=today, total=0, sessions={})
        used = _calls["sessions"].get(session_id, 0)
        if _calls["total"] >= TOTAL_DAILY_LIMIT or used >= SESSION_DAILY_LIMIT:
            return False
        _calls["total"] += 1
        _calls["sessions"][session_id] = used + 1
        return True


def ask_json(name, system, data, schema, session_id, images=()):
    """매뉴얼(system)과 data 를 보내고 schema 모양의 답(dict)을 받는다. 못 받으면 None. images: [(사진 bytes, mime), ...]"""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        return None
    if not _take_turn(session_id or "-"):
        log.warning("AI %s: 오늘 한도를 넘어 규칙으로 답함", name)
        return None
    model = os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODEL
    # 미리 생각하는 단계를 끄면 말하기가 약 4.5초에서 1.2초로 준다 (12/11 비교). 끌 수 없는 모델이 있어 Haiku 만 끈다
    options = {"thinking": {"type": "disabled"}} if model.startswith("claude-haiku-5") else {}
    try:
        response = _client(api_key).messages.create(
            model=model,
            max_tokens=MAX_TOKENS,
            # 매뉴얼은 매번 같으므로 캐시에 두고 싸게 다시 읽는다
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": [
                *({"type": "image", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(image).decode()}}
                  for image, mime in images),
                {"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            **options,
        )
    except anthropic.AnthropicError as e:
        # 손님 말과 키가 남지 않게 오류 종류만 적는다
        log.warning("AI %s 실패: %s %s", name, type(e).__name__, getattr(e, "status_code", ""))
        return None
    u = response.usage
    log.info("AI %s: 입력 %s, 캐시 읽음 %s, 캐시 저장 %s, 출력 %s 토큰", name,
             u.input_tokens, u.cache_read_input_tokens, u.cache_creation_input_tokens, u.output_tokens)
    if response.stop_reason != "end_turn":  # 거절했거나 답이 잘림
        log.warning("AI %s 답을 쓰지 않음: %s", name, response.stop_reason)
        return None
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except ValueError:
        log.warning("AI %s 답이 JSON 이 아님", name)
        return None


def obj(properties):
    """모든 칸을 꼭 채우는 JSON 스키마."""
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}
