"""
[service.py] 출석 규칙 (이 프로젝트의 핵심)

"출석해도 되는가?"를 판단하는 규칙이 전부 여기 있다.
웹(FastAPI)이나 DB(Supabase) 코드는 섞지 않아서, 규칙만 따로 읽고 테스트할 수 있다.

[중요한 함수 2개]
    check_entry()  QR을 찍고 들어왔을 때: 오늘 활동일/시간/회차 서명인지 검사
    check_in()     이름 확인 → 동명이인 전화번호 뒤 4자리 확인 → 중복·대리출석 확인 → 출석 저장

[결과를 돌려주는 방식]
    모든 판단 결과는 Result(status=...)로 돌려준다.
    status는 "ok", "need_phone_last4", "expired_qr" 같은 짧은 영어 이름이고,
    화면에 보여줄 한국어 문장은 아래 MESSAGES에서 status로 찾아 쓴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from .config import Settings
from .repo import DuplicateAttendance, DuplicateDevice, Session
from .tokens import read_session_token

WEEKDAYS = "월화수목금토일"  # date.weekday(): 월요일=0 ... 일요일=6

# status → 화면에 보여줄 문장
MESSAGES = {
    "ok": "출석 완료",
    "already": "오늘은 이미 출석했어요.",
    "no_session": "오늘은 출석을 받는 날이 아니에요.",
    "not_open": "지금은 출석 시간이 아니에요.",
    "invalid_token": "출석용 QR이 아니에요. 동아리실에 있는 QR을 다시 찍어 주세요.",
    "expired_qr": "다른 활동일의 QR이에요. 오늘 화면에 표시된 QR을 다시 찍어 주세요.",
    "name_required": "이름을 입력해 주세요.",
    "not_found": "등록된 이름이 없어요. 운영진에게 회원 등록을 요청해 주세요.",
    "need_phone_last4": "같은 이름이 있어요. 전화번호 뒤 4자리를 입력해 주세요.",
    "need_phone_last4_always": "전화번호 뒤 4자리를 입력해 주세요.",
    "wrong_phone_last4": "이름과 전화번호 뒤 4자리가 맞지 않아요. 입력 내용을 확인하거나 운영진에게 문의해 주세요.",
    "ambiguous_phone_last4": "이름과 전화번호 뒤 4자리가 같은 회원이 있어요. 운영진에게 출석 확인을 요청해 주세요.",
    "already_other": "이 이름은 오늘 다른 휴대폰으로 이미 출석했어요. 본인이 아니라면 운영진에게 알려 주세요.",
    "device_used": "이 휴대폰으로 오늘 다른 사람이 이미 출석했어요. 본인 휴대폰으로 출석해 주세요.",
}


@dataclass
class Result:
    """판단 결과 하나. 예) Result("ok", name="김준혁")"""
    status: str                     # 결과 이름 (MESSAGES의 키)
    name: str | None = None         # 회원 이름 (출석 성공했을 때만)
    extra: dict = field(default_factory=dict)  # 그 밖의 정보 (예: 출석 시간 "18:00–22:00")

    def to_json(self) -> dict:
        """휴대폰 화면(checkin.js)으로 보낼 JSON 모양으로 바꾼다."""
        return {
            "status": self.status,
            "message": MESSAGES.get(self.extra.get("message_key", self.status), ""),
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
      3) 서명이 올바른 활동일 토큰인가 → 아니면 invalid_token
      4) 토큰의 날짜와 회차가 오늘 활동일과 같은가 → 아니면 expired_qr

    반환: (문제, 활동일). 문제가 없으면 문제 자리에 None.
    """
    problem, session = _check_session(repo, settings, now)
    if problem:
        return problem, session
    scanned = read_session_token(token, settings.qr_secret)
    if scanned is None:
        return Result("invalid_token"), session
    if scanned != (session.id, session.date):
        return Result("expired_qr"), session
    return None, session


# ---------------------------------------------------------------------------
# 2. 출석하기 버튼을 눌렀을 때
# ---------------------------------------------------------------------------
def check_in(
    repo,
    settings: Settings,
    *,
    token: str,          # QR 주소에 붙어 있던 토큰
    name: str,                # 입력한 이름
    phone_last4: str | None,   # 입력한 전화번호 뒤 4자리 (동명이인 확인용)
    device_id: str,      # 이 휴대폰의 기기 번호 (쿠키)
    now: datetime | None = None,
) -> Result:
    """
    출석하기 버튼을 눌렀을 때 실행되는 출석 처리 전체.
    위에서부터 하나씩 확인하다가 문제가 생기면 바로 그 결과를 돌려주고 끝낸다.
    """
    now = now or utcnow()

    # 1) 오늘 활동일인지, 출석 시간인지, 오늘 회차의 QR이 맞는지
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

    # 3) 동명이인은 전화번호 뒤 4자리로 구분. 앞자리 0도 문자열 그대로 보존한다.
    phone_last4 = (phone_last4 or "").strip()
    if len(members) > 1 or settings.require_phone_last4 or phone_last4:
        if not phone_last4:
            key = "need_phone_last4" if len(members) > 1 else "need_phone_last4_always"
            return Result("need_phone_last4", extra={"message_key": key})
        if not re.fullmatch(r"[0-9]{4}", phone_last4):
            return Result("wrong_phone_last4")
        members = [m for m in members if m.phone_last4 == phone_last4]
        if not members:
            return Result("wrong_phone_last4")
        if len(members) > 1:
            return Result("ambiguous_phone_last4")
    member = members[0]

    # 4) 이 휴대폰으로 이미 출석했으면 기존 출석 상태만 알려준다.
    existing = repo.get_attendance(session.id, member.id)
    if existing and existing.status == "present" and existing.device_id == device_id:
        return Result("already", name=member.name)

    # 5) 대리출석 막기: 이 휴대폰으로 오늘 '다른 사람'이 이미 출석했으면 거절
    #    (한 사람이 친구 이름까지 여러 명을 출석시키는 걸 막음)
    other = repo.find_present_by_device(session.id, device_id)
    if other and other.member_id != member.id:
        return Result("device_used")

    #    이 이름이 '다른 휴대폰'으로 이미 출석했으면 거절한다.
    if existing and existing.status == "present":
        return Result("already_other")

    # 6) 별도 확인번호 없이 출석 상태와 기기·시각만 저장한다.
    try:
        if existing:
            repo.mark_present(existing.id, device_id, now)
        else:
            repo.insert_present(session.id, member.id, device_id, now)
        return Result("ok", name=member.name)
    except DuplicateDevice:
        return Result("device_used")
    except DuplicateAttendance:
        # 같은 사람이 동시에 두 번 누르면 먼저 저장된 기록을 기준으로 응답한다.
        again = repo.get_attendance(session.id, member.id)
        if again and again.device_id == device_id:
            return Result("already", name=member.name)
        return Result("already_other")
