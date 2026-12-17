"""달수 끝말 검사. "유"는 "~요"로 끝나는 말의 "요" 자리에만 온다. "주겠요"가 틀리니 "주겠유"도 틀리다 (→ 주겠쥬, 주겠네유)."""

import re

VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
BEFORE_YU = "ㅏㅐㅑㅓㅔㅕㅖㅗㅘㅙㅝㅞ"  # 줘유, 네유, 데유, 해유, 와유, 봐유, 돼유, 까유, 래유, 고유


def wrong_ending(text):
    """문장 끝에 "주겠유", "좋유", "날이유"처럼 "유"만 붙인 말이 있는가."""
    for before in re.findall(r"([가-힣])유(?=\s*(?:[.?!,~…]|$))", text):
        vowel, final = divmod((ord(before) - ord("가")) % 588, 28)
        if before in "든걸지":  # 거든유, 는걸유, 주겠지유
            continue
        if final or before == "하" or VOWELS[vowel] not in BEFORE_YU:
            return True
    return False
