"""
[service.py] 출석 규칙 (이 프로젝트의 핵심)

"출석해도 되는가?"를 판단하는 규칙이 전부 여기 있다.
웹(FastAPI)이나 DB(Supabase) 코드는 섞지 않아서, 규칙만 따로 읽고 테스트할 수 있다.

[중요한 함수 2개]
    check_entry()  QR을 찍고 들어왔을 때: 오늘 활동일인지, 출석 시간인지, 오늘 QR이 맞는지
    check_in()     출석하기 버튼을 눌렀을 때: 이름 확인 → 같은 이름이면 학번 → 중복·대리출석 확인 → 난수 발급·저장

[결과를 돌려주는 방식]
    모든 판단 결과는 Result(status=...)로 돌려준다.
    status는 "ok", "need_student_id", "wrong_slot" 같은 짧은 영어 이름이고,
    화면에 보여줄 한국어 문장은 아래 MESSAGES에서 status로 찾아 쓴다.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import Settings
from .repo import DuplicateAttendance, DuplicateCode, Session
from .tokens import find_slot

WEEKDAYS = "월화수목금토일"  # date.weekday(): 월요일=0 ... 일요일=6

# status → 화면에 보여줄 문장
MESSAGES = {
    "ok": "출석 완료",
    "already": "오늘은 이미 출석했어요.",
    "no_session": "오늘은 출석을 받는 날이 아니에요.",
    "not_open": "지금은 출석 시간이 아니에요.",
    "invalid_token": "출석용 QR이 아니에요. 동아리실에 있는 QR을 다시 찍어 주세요.",
    "wrong_slot": "지난 활동일 QR이에요. 오늘 동아리실에 있는 QR을 찍어 주세요.",
    "name_required": "이름을 입력해 주세요.",
    "not_found": "등록된 이름이 없어요. 운영진에게 회원 등록을 요청해 주세요.",
    "need_student_id": "같은 이름이 있어요. 학번을 입력해 주세요.",
    "need_student_id_always": "학번을 입력해 주세요.",
    "wrong_student_id": "이름과 학번이 맞는 회원이 없어요. 학번을 다시 확인해 주세요.",
    "already_other": "이 이름은 오늘 다른 휴대폰으로 이미 출석했어요. 본인이 아니라면 운영진에게 알려 주세요.",
    "device_used": "이 휴대폰으로 오늘 다른 사람이 이미 출석했어요. 본인 휴대폰으로 출석해 주세요.",
    "busy": "잠시 후 다시 눌러 주세요.",
}


@dataclass
class Result:
    """판단 결과 하나. 예) Result("ok", code="4821", name="김준혁")"""
    status: str                     # 결과 이름 (MESSAGES의 키)
    code: str | None = None         # 출석 난수 (출석 성공했을 때만)
    name: str | None = None         # 회원 이름 (출석 성공했을 때만)
    extra: dict = field(default_factory=dict)  # 그 밖의 정보 (예: 출석 시간 "18:00–22:00")

    def to_json(self) -> dict:
        """휴대폰 화면(checkin.js)으로 보낼 JSON 모양으로 바꾼다."""
        return {
            "status": self.status,
            "message": MESSAGES.get(self.extra.get("message_key", self.status), ""),
            "code": self.code,
            "name": self.name,
            **{k: v for k, v in self.extra.items() if k != "message_key"},
        }


# ---------------------------------------------------------------------------
# 날짜·글자 도우미
# ---------------------------------------------------------------------------
def utcnow() -> datetime:
    """지금 시각 (UTC 기준). DB에도 UTC로 저장되므로 비교할 때 기준을 맞춘다."""
    return datetime.now(timezone.utc)


def local_today(settings: Settings, now: datetime) -> date:
    """지금이 한국 시간으로 몇 월 며칠인지. (UTC로 보면 밤 9시 이후가 다음 날이 되는 문제를 막음)"""
    return now.astimezone(ZoneInfo(settings.timezone)).date()


def date_label(day: date) -> str:
    """2026-10-28 → '10월 28일 수요일'"""
    return f"{day.month}월 {day.day}일 {WEEKDAYS[day.weekday()]}요일"


def hours_label(session: Session, settings: Settings) -> str:
    """활동일의 출석 시간 → '18:00–22:00'"""
    tz = ZoneInfo(settings.timezone)
    return f"{session.opens_at.astimezone(tz):%H:%M}–{session.closes_at.astimezone(tz):%H:%M}"


def normalize_name(raw: str) -> str:
    """이름에서 띄어쓰기를 모두 지운다. '김 준혁' → '김준혁' (DB에도 띄어쓰기 없이 저장)"""
    return re.sub(r"\s+", "", raw or "")


# ---------------------------------------------------------------------------
# 1. QR을 찍고 들어왔을 때
# ---------------------------------------------------------------------------
def _check_session(repo, settings: Settings, now: datetime) -> tuple[Result | None, Session | None]:
    """오늘 활동일이 있고 지금이 출석 시간인지. 문제가 없으면 (None, 오늘 활동일)."""
    session = repo.get_session_for_date(local_today(settings, now))
    if session is None:
        return Result("no_session"), None              # sessions 테이블에 오늘 날짜가 없음
    if not (session.opens_at <= now <= session.closes_at):
        return Result("not_open", extra={"hours": hours_label(session, settings)}), session
    return None, session


def check_entry(repo, settings: Settings, token: str, now: datetime) -> tuple[Result | None, Session | None]:
    """
    QR 주소(/c?t=토큰)로 들어왔을 때 출석 화면을 보여줘도 되는지 확인한다.

    확인 순서
      1) 오늘 활동일이 있는가
      2) 지금이 출석 시간인가
      3) 토큰이 1·2·3번 QR 중 하나인가   → 아니면 invalid_token (아무렇게나 만든 주소)
      4) 그 번호가 오늘 쓰는 QR 번호인가 → 아니면 wrong_slot (지난 활동일 QR 사진)

    반환: (문제, 활동일). 문제가 없으면 문제 자리에 None.
    """
    problem, session = _check_session(repo, settings, now)
    if problem:
        return problem, session
    slot = find_slot(token, settings.qr_secret, settings.qr_slots)
    if slot is None:
        return Result("invalid_token"), session
    if slot != session.qr_slot:
        return Result("wrong_slot", extra={"scanned_slot": slot}), session
    return None, session


# ---------------------------------------------------------------------------
# 2. 출석하기 버튼을 눌렀을 때
# ---------------------------------------------------------------------------
def _new_code(used: set[str]) -> str:
    """오늘 아직 안 쓴 4자리 난수를 하나 뽑는다. (0000 ~ 9999)"""
    for _ in range(100):
        # secrets: 예측하기 어려운 난수를 만드는 파이썬 기본 모듈 (random보다 안전)
        code = f"{secrets.randbelow(10000):04d}"   # :04d → 7이면 "0007"처럼 4자리로 맞춤
        if code not in used:
            return code
    raise RuntimeError("오늘 쓸 수 있는 난수가 부족해요.")


def check_in(
    repo,
    settings: Settings,
    *,
    token: str,          # QR 주소에 붙어 있던 토큰
    name: str,                # 입력한 이름
    student_id: str | None,   # 입력한 학번 (같은 이름이 있을 때만)
    device_id: str,      # 이 휴대폰의 기기 번호 (쿠키)
    now: datetime | None = None,
) -> Result:
    """
    출석하기 버튼을 눌렀을 때 실행되는 출석 처리 전체.
    위에서부터 하나씩 확인하다가 문제가 생기면 바로 그 결과를 돌려주고 끝낸다.
    """
    now = now or utcnow()

    # 1) 오늘 활동일인지, 출석 시간인지, 오늘 번호의 QR이 맞는지
    #    (화면을 열 때 이미 확인했지만, 버튼을 누를 때 한 번 더 확인한다.
    #     화면을 열어 둔 채 출석 시간이 지나거나, 주소를 조작해서 보내는 경우를 막기 위해)
    problem, session = check_entry(repo, settings, token, now)
    if problem:
        return problem

    # 2) 사용자 테이블(members)에서 이름으로 회원 찾기
    name = normalize_name(name)
    if not name:
        return Result("name_required")
    members = repo.find_members_by_name(name)
    if not members:
        return Result("not_found")                     # 등록되지 않은 이름

    # 3) DB에 같은 이름이 있으면 학번으로 구분
    #    - 같은 이름이 2명 이상이거나
    #    - '항상 학번 받기' 설정이 켜져 있거나
    #    - 사용자가 학번을 이미 입력했으면 → 학번으로 한 명을 골라낸다
    #    같은 이름이 1명뿐이면 학번 없이 바로 다음 단계로 간다.
    student_id = re.sub(r"\s+", "", student_id or "")   # 띄어쓰기는 지움
    if len(members) > 1 or settings.require_student_id or student_id:
        if not student_id:
            # 화면에 '학번' 칸을 보여주라는 신호
            key = "need_student_id" if len(members) > 1 else "need_student_id_always"
            return Result("need_student_id", extra={"message_key": key})
        if not student_id.isdigit():                    # 숫자가 아니면
            return Result("wrong_student_id")
        members = [m for m in members if m.student_id == student_id]
        if not members:
            return Result("wrong_student_id")
    member = members[0]

    # 4) 이 휴대폰으로 이미 출석했으면, 새로 만들지 않고 그때 받은 난수를 다시 보여준다
    existing = repo.get_attendance(session.id, member.id)
    if existing and existing.status == "present" and existing.device_id == device_id:
        return Result("already", code=existing.confirm_code, name=member.name)

    # 5) 대리출석 막기: 이 휴대폰으로 오늘 '다른 사람'이 이미 출석했으면 거절
    #    (한 사람이 친구 이름까지 여러 명을 출석시키는 걸 막음)
    other = repo.find_present_by_device(session.id, device_id)
    if other and other.member_id != member.id:
        return Result("device_used")

    #    이 이름이 '다른 휴대폰'으로 이미 출석했으면 거절하고, 그 사람의 난수는 보여주지 않는다
    if existing and existing.status == "present":
        return Result("already_other")

    # 6) 오늘 안 겹치는 4자리 난수를 만들어 DB에 저장
    for _ in range(5):
        code = _new_code(repo.used_codes(session.id))
        try:
            if existing:
                # 운영진이 미리 '공결' 등으로 넣어 둔 줄이 있으면 그 줄을 '출석'으로 바꿈
                repo.mark_present(existing.id, code, device_id, now)
            else:
                repo.insert_present(session.id, member.id, code, device_id, now)
            return Result("ok", code=code, name=member.name)   # 출석 성공!
        except DuplicateCode:
            # 두 사람이 거의 동시에 눌러서 같은 난수가 뽑힌 경우 → 다시 뽑기
            continue
        except DuplicateAttendance:
            # 같은 사람이 거의 동시에 두 번 누른 경우 → 먼저 저장된 기록 기준으로 응답
            again = repo.get_attendance(session.id, member.id)
            if again and again.device_id == device_id:
                return Result("already", code=again.confirm_code, name=member.name)
            return Result("already_other")
    return Result("busy")
