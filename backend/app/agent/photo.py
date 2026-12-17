"""사진 확인 AI: 도감에 올린 사진이 가게 사진·메뉴 사진이 맞는지 본다. 매뉴얼은 prompts/photo.md."""

from app.agent.client import ask_json, load_prompt, obj

_SCHEMA = obj({"out": {"type": "boolean"}, "menu": {"type": "boolean"}})
_WRONG = {"out": "가게 사진이 아닌 것 같아유. 간판이나 가게가 보이는 사진으로 바꿔 줘유",
          "menu": "메뉴 사진이 아닌 것 같아유. 음식이나 메뉴판이 보이는 사진으로 바꿔 줘유"}


def wrong_photo(photos, user_id):
    """photos: {"out": (image, mime), "menu": (image, mime)}. 아닌 사진이 있으면 손님에게 할 말, 괜찮으면 None.
    shortcut: AI 를 못 쓰면(키 없음·한도·오류) 그냥 통과시킨다. 장난 사진이 늘면 나중에 다시 확인하게 바꾼다."""
    ai = ask_json("사진", load_prompt("photo.md"), {"순서": ["가게 사진", "메뉴 사진"]}, _SCHEMA,
                  f"photo-{user_id}", images=[photos["out"], photos["menu"]])
    if not ai or (ai["out"] and ai["menu"]):
        return None
    if not ai["out"] and not ai["menu"]:
        return "두 장 다 가게나 메뉴 사진이 아닌 것 같아유. 다른 사진으로 올려 줘유"
    return _WRONG["menu" if ai["out"] else "out"]
