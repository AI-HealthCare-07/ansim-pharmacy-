"""서류가 본인 것인지에 대한 서버 판단. 화면이 아니라 서버가 최종으로 막는다."""
ALLOWED = {"CONFIRMED_AUTO", "CONFIRMED_SELF"}


def after_upload(verdict: str) -> str:
    """글자 읽기 직후 상태. 다른 사람으로 보이면 바로 막고, 이름·연도가 일치하면 자동 통과, 나머지는 본인 확인을 기다린다."""
    if verdict == "DIFFERENT":
        return "BLOCKED"
    return "PENDING"  # 이름·연도가 같아도 같은 이름의 다른 사람일 수 있어 본인 확인을 받는다


def after_answer(current: str, verdict: str, is_mine: bool) -> str:
    """'내 서류예요' 답변 후 상태. 이미 막힌 서류는 답변으로 풀 수 없고, 다른 사람으로 보이는 서류도 직접 확인으로 풀 수 없다."""
    if current == "BLOCKED" or verdict == "DIFFERENT" or not is_mine:
        return "BLOCKED"
    return "CONFIRMED_AUTO" if current == "CONFIRMED_AUTO" else "CONFIRMED_SELF"


def allowed(status: str) -> bool:
    return status in ALLOWED
