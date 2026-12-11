"""서류가 본인 것인지에 대한 서버 판단. 화면이 아니라 서버가 최종으로 막는다."""
ALLOWED = {"CONFIRMED_AUTO", "CONFIRMED_SELF"}


def after_upload(verdict: str) -> str:
    """글자 읽기 직후 상태. 다른 사람으로 보이면 바로 막고, 이름·연도가 일치하면 자동 통과, 나머지는 본인 확인을 기다린다."""
    if verdict == "DIFFERENT":
        return "BLOCKED"
    return "PENDING"  # 이름·연도가 같아도 같은 이름의 다른 사람일 수 있어 본인 확인을 받는다


VERIFIED = {"SAME", "LIKELY"}  # 서류의 이름·생년월일이 회원 정보와 맞음(LIKELY는 생년월일만 맞고 이름을 읽지 못한 경우)


def after_answer(current: str, verdict: str, is_mine: bool) -> str:
    """'내 서류예요' 답변 후 상태. 이미 막힌 서류는 답변으로 풀 수 없다.
    본인 답변만으로는 통과시키지 않는다: 서류의 이름·생년월일이 회원 정보와 맞는다고 확인된 경우(SAME·LIKELY)에만 통과하고,
    다르거나(DIFFERENT) 읽지 못해 확인할 수 없으면(UNKNOWN) 막는다."""
    if current == "BLOCKED" or not is_mine or verdict not in VERIFIED:
        return "BLOCKED"
    return "CONFIRMED_AUTO" if current == "CONFIRMED_AUTO" else "CONFIRMED_SELF"


def allowed(status: str) -> bool:
    return status in ALLOWED
