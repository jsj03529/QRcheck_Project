"""
[repo.py] 데이터 저장소 (DB와 대화하는 부분)

출석 규칙(service.py)은 "회원을 찾아줘", "출석 기록을 넣어줘"처럼 부탁만 하고,
실제로 DB에서 읽고 쓰는 일은 이 파일이 맡는다.

저장소는 두 종류가 있고, 메서드 이름과 모양이 똑같다.
    - SupabaseRepo : 실제 Supabase(Postgres) 테이블을 사용
    - MemoryRepo   : Supabase 없이 돌려보는 데모용. 파이썬 리스트에 저장해서 서버를 끄면 사라짐

그래서 service.py는 지금 어느 저장소를 쓰는지 몰라도 된다.
.env의 DATA_BACKEND 값에 따라 맨 아래 build_repo()가 둘 중 하나를 골라준다.

[메서드 한눈에 보기]
    get_session_for_date(날짜)              오늘 활동일 정보 (없으면 None)
    find_members_by_name(이름)              이름이 같은 회원 목록 (같은 이름이면 2명 이상)
    get_attendance(활동일, 회원)            이 회원의 그날 출석 기록
    find_present_by_device(활동일, 기기)    이 휴대폰으로 그날 출석한 기록
    insert_present(...)                     출석 기록 새로 넣기
    mark_present(...)                       '공결' 등으로 미리 있던 기록을 출석으로 바꾸기
"""
from __future__ import annotations

import itertools
from threading import RLock
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


# ---------------------------------------------------------------------------
# 저장할 때 생길 수 있는 "중복" 오류
#   같은 날 같은 회원/기기의 중복 출석은 DB가 거절한다.
# ---------------------------------------------------------------------------
class DuplicateAttendance(Exception):
    """같은 활동일에 같은 회원이 이미 기록돼 있음"""


class DuplicateDevice(Exception):
    """같은 활동일에 같은 기기로 다른 회원이 이미 출석함"""


class SessionConflict(Exception):
    """설정을 읽은 뒤 해당 날짜의 활동일이 생성되거나 삭제됨"""


# ---------------------------------------------------------------------------
# 테이블 한 줄을 파이썬 객체로 옮겨 담는 그릇 (sql/schema.sql의 테이블과 1:1)
#   @dataclass를 붙이면 __init__ 같은 걸 자동으로 만들어줘서 짧게 쓸 수 있다.
# ---------------------------------------------------------------------------
@dataclass
class Member:
    """members 테이블 한 줄 = 회원 한 명"""
    id: int
    name: str
    student_id: str                # 관리자 명단용 학번
    is_active: bool = True         # 탈퇴하면 False
    phone_last4: str | None = None # 동명이인 확인용. 전체 전화번호는 저장하지 않음
    created_at: datetime | None = None  # 가입 전 활동은 집계에서 제외


@dataclass
class Session:
    """sessions 테이블 한 줄 = 활동일 하루"""
    id: int
    date: date
    title: str                     # 예: "정기 모임"
    opens_at: datetime             # 출석 받기 시작하는 시각
    closes_at: datetime            # 출석 마감 시각 (지나면 자동 결석 대상)
    qr_slot: int = 1               # 이전 DB 호환용. 날짜별 토큰에는 사용하지 않음


@dataclass
class Attendance:
    """attendance 테이블 한 줄 = 한 회원의 하루 출석 기록"""
    id: int
    session_id: int                # 어느 활동일인지
    member_id: int                 # 누구인지
    status: str                    # present(출석) / absent(결석) / excused(공결)
    confirm_code: str | None       # 이전 DB 기록 호환용. 새 출석에는 발급하지 않음
    device_id: str | None          # 출석한 휴대폰 (쿠키에 저장된 기기 번호)
    checked_at: datetime | None    # 출석 시각


# ===========================================================================
# 1) 메모리 저장소 (데모용)
# ===========================================================================
# 데모 모드에서 미리 넣어 두는 회원. 김민수가 두 명이라 동명이인 화면을 시험해볼 수 있다.
DEMO_MEMBERS = [
    ("김준혁", "20231234", "1234"),
    ("이서연", "20230001", "5678"),
    ("김민수", "20221111", "1111"),
    ("김민수", "20242222", "0022"),  # 같은 이름·앞자리 0 테스트용
    ("박지훈", "20213333", "3333"),
]


class MemoryRepo:
    """
    Supabase 없이 파이썬 리스트에 저장하는 저장소.
    - 처음 써보거나 화면만 확인할 때 (DATA_BACKEND=memory)
    - 테스트 코드에서
    서버를 끄면 데이터가 모두 사라진다.
    """

    def __init__(self, timezone: str = "Asia/Seoul", demo: bool = True):
        self.tz = ZoneInfo(timezone)
        self.demo = demo
        self._ids = itertools.count(1)          # 1, 2, 3 ... 순서대로 id를 나눠주는 번호표
        self.members: list[Member] = []
        self.sessions: dict[date, Session] = {}  # 날짜 → 활동일
        self.attendance: list[Attendance] = []
        self._write_lock = RLock()
        if demo:
            self._seed_demo()

    def _seed_demo(self) -> None:
        """데모용 예시 데이터: 회원 5명과 지난 4주 활동일."""
        for name, student_id, phone_last4 in DEMO_MEMBERS:
            self.add_member(name, student_id, phone_last4)
        today = datetime.now(self.tz).date()
        for weeks_ago in (4, 3, 2, 1):
            day = today - timedelta(weeks=weeks_ago)
            start = datetime.combine(day, time(18, 0), self.tz)  # 그날 18:00 시작
            self.add_session(day, start, start + timedelta(hours=4))  # 22:00 마감
        # 오늘 활동일은 처음 조회할 때 준비한다.

    # ---------------- 데모·테스트에서 데이터를 넣을 때 쓰는 도우미 ----------------
    def add_member(self, name: str, student_id: str, phone_last4: str | None = None) -> Member:
        member = Member(next(self._ids), name, student_id, phone_last4=phone_last4)
        self.members.append(member)
        return member

    def add_session(
        self, day: date, opens_at: datetime, closes_at: datetime, title: str = "정기 모임", qr_slot: int | None = None
    ) -> Session:
        if qr_slot is None:
            qr_slot = 1  # 이전 DB 스키마 호환용 기본값
        session = Session(next(self._ids), day, title, opens_at, closes_at, qr_slot)
        self.sessions[day] = session
        return session

    # ---------------- 출석 페이지에서 쓰는 메서드 ----------------
    def get_session_for_date(self, day: date) -> Session | None:
        with self._write_lock:
            session = self.sessions.get(day)
            if session is None and self.demo:
                start = datetime.combine(day, time(0, 0), self.tz)
                session = self.add_session(day, start, start + timedelta(days=1, seconds=-1), "데모 활동일")
            return session

    def find_session_for_admin(self, day: date) -> Session | None:
        # 과거 조회만으로 데모 활동일을 만들지 않는다. 오늘 데모만 기존 규칙대로 준비한다.
        if self.demo and day == datetime.now(self.tz).date():
            return self.get_session_for_date(day)
        return self.sessions.get(day)

    def list_active_members(self) -> list[Member]:
        return [m for m in self.members if m.is_active]

    def save_session_time(self, day: date, opens_at: datetime, closes_at: datetime,
                          session_id: int | None) -> Session:
        with self._write_lock:
            current = self.sessions.get(day)
            if (current.id if current else None) != session_id:
                raise SessionConflict()
            if current:
                current.opens_at, current.closes_at = opens_at, closes_at
                return current
            return self.add_session(day, opens_at, closes_at, "테스트·시연")

    def list_attendance(self, session_id: int) -> list[Attendance]:
        return [a for a in self.attendance if a.session_id == session_id]

    def finalize_attendance(self, now: datetime) -> None:
        with self._write_lock:
            for session in self.sessions.values():
                if session.closes_at >= now:
                    continue
                for member in self.list_active_members():
                    if member.created_at and member.created_at > session.closes_at:
                        continue
                    row = self.get_attendance(session.id, member.id)
                    if not row:
                        self.attendance.append(Attendance(next(self._ids), session.id, member.id, "absent", None, None, None))
                    elif row.status != "present":
                        row.status = "absent"

    def member_stats(self, day: date, now: datetime) -> dict:
        result = {}
        for member in self.list_active_members():
            sessions = [s for s in self.sessions.values() if s.date <= day and s.opens_at <= now
                        and (member.created_at is None or member.created_at <= s.closes_at)]
            present = sum(bool((row := self.get_attendance(s.id, member.id)) and row.status == "present") for s in sessions)
            result[member.id] = {"present": present, "total": len(sessions)}
        return result

    def find_members_by_name(self, name: str) -> list[Member]:
        return [m for m in self.members if m.name == name and m.is_active]

    def get_attendance(self, session_id: int, member_id: int) -> Attendance | None:
        # next(..., None): 조건에 맞는 첫 번째 것을 꺼내고, 없으면 None
        return next(
            (a for a in self.attendance if a.session_id == session_id and a.member_id == member_id), None
        )

    def find_present_by_device(self, session_id: int, device_id: str) -> Attendance | None:
        return next(
            (
                a
                for a in self.attendance
                if a.session_id == session_id and a.device_id == device_id and a.status == "present"
            ),
            None,
        )

    def insert_present(self, session_id: int, member_id: int, device_id: str, now: datetime) -> Attendance:
        with self._write_lock:
            if self.get_attendance(session_id, member_id):
                raise DuplicateAttendance()
            if any(a.session_id == session_id and a.device_id == device_id and a.status == "present" for a in self.attendance):
                raise DuplicateDevice()
            row = Attendance(next(self._ids), session_id, member_id, "present", None, device_id, now)
            self.attendance.append(row)
            return row

    def mark_present(self, attendance_id: int, device_id: str, now: datetime) -> None:
        with self._write_lock:
            row = next(a for a in self.attendance if a.id == attendance_id)
            if row.status == "present":
                raise DuplicateAttendance()
            if any(a.session_id == row.session_id and a.device_id == device_id and a.status == "present" for a in self.attendance):
                raise DuplicateDevice()
            row.status, row.device_id, row.checked_at = "present", device_id, now


# ===========================================================================
# 2) Supabase 저장소 (실제 운영용)
# ===========================================================================
# Supabase가 돌려주는 데이터는 {"id": 1, "date": "2026-10-28", ...} 같은 딕셔너리라서
# 위의 Member / Session / Attendance 객체로 옮겨 담는 작은 함수들을 둔다.
def _dt(value: str | None) -> datetime | None:
    """'2026-10-28T09:00:00+00:00' 같은 글자를 datetime으로 바꾼다."""
    return datetime.fromisoformat(value) if value else None


def _session(row: dict) -> Session:
    return Session(
        id=row["id"],
        date=date.fromisoformat(row["date"]),
        title=row.get("title") or "활동일",
        opens_at=_dt(row["opens_at"]),
        closes_at=_dt(row["closes_at"]),
        qr_slot=int(row.get("qr_slot") or 1),
    )


def _attendance(row: dict) -> Attendance:
    return Attendance(
        id=row["id"],
        session_id=row["session_id"],
        member_id=row["member_id"],
        status=row["status"],
        confirm_code=row.get("confirm_code"),
        device_id=row.get("device_id"),
        checked_at=_dt(row.get("checked_at")),
    )


class SupabaseRepo:
    """
    supabase-py 라이브러리로 Supabase 테이블을 읽고 쓰는 저장소.

    쿼리 읽는 법 (SQL과 비교):
        self.db.table("members").select("*").eq("name", "김준혁").execute()
        ==  SELECT * FROM members WHERE name = '김준혁';
    결과는 res.data 에 딕셔너리 리스트로 들어 있다.
    """

    def __init__(self, url: str, service_role_key: str, timezone: str = "Asia/Seoul"):
        if not url or not service_role_key:
            raise RuntimeError("SUPABASE_URL과 SUPABASE_SERVICE_ROLE_KEY를 .env에 넣어주세요.")
        from supabase import create_client  # 데모 모드에서는 필요 없어서 여기서 불러온다

        self.db = create_client(url, service_role_key)
        self.timezone = timezone

    def find_session_for_admin(self, day: date) -> Session | None:
        return self.get_session_for_date(day)

    def save_session_time(self, day: date, opens_at: datetime, closes_at: datetime,
                          session_id: int | None) -> Session:
        payload = {"opens_at": opens_at.isoformat(), "closes_at": closes_at.isoformat(), "closed": False}
        try:
            if session_id is None:
                response = self.db.table("sessions").insert({
                    **payload, "date": day.isoformat(), "title": "테스트·시연",
                }).execute()
            else:
                response = (self.db.table("sessions").update(payload)
                            .eq("id", session_id).eq("date", day.isoformat()).execute())
        except Exception as error:
            if getattr(error, "code", None) == "23505":
                raise SessionConflict() from error
            raise
        if not response.data:
            raise SessionConflict()
        return _session(response.data[0])

    def _all_rows(self, table: str, fields: str, column: str, value) -> list[dict]:
        rows = []
        while True:
            page = self.db.table(table).select(fields).eq(column, value).order("id").range(len(rows), len(rows) + 499).execute().data
            rows.extend(page)
            if not page:
                return rows

    def list_active_members(self) -> list[Member]:
        return [Member(r["id"], r["name"], r["student_id"], r["is_active"], created_at=_dt(r.get("created_at")))
                for r in self._all_rows("members", "id,name,student_id,is_active,created_at", "is_active", True)]

    def list_attendance(self, session_id: int) -> list[Attendance]:
        return [_attendance(r) for r in self._all_rows("attendance", "id,session_id,member_id,status,checked_at", "session_id", session_id)]

    def finalize_attendance(self, now: datetime) -> None:
        self.db.rpc("finalize_attendance").execute()

    def member_stats(self, day: date, now: datetime) -> dict:
        rows = self.db.rpc("attendance_member_stats", {"p_through_date": day.isoformat()}).execute().data
        return {row["member_id"]: {"present": row["present_count"], "total": row["total_count"]} for row in rows}

    @staticmethod
    def _raise_duplicate(error: Exception) -> None:
        """
        Supabase가 '중복이라 저장 못 함' 오류(Postgres 오류 코드 23505)를 주면
        어느 제약에 걸렸는지 보고 DuplicateDevice / DuplicateAttendance 로 바꿔서 던진다.
        그 밖의 오류는 그대로 다시 던진다.
        """
        text = f"{error} {getattr(error, 'message', '')} {getattr(error, 'details', '')}"
        if getattr(error, "code", None) == "23505" or "duplicate key" in text:
            if "attendance_present_device_unique" in text:
                raise DuplicateDevice() from error
            raise DuplicateAttendance() from error    # 같은 날 같은 회원
        raise error

    # ---------------- 출석 페이지에서 쓰는 메서드 ----------------
    def get_session_for_date(self, day: date) -> Session | None:
        # 정기 일정에 해당하면 DB가 오늘 활동일을 한 번만 준비한다.
        res = self.db.rpc("ensure_attendance_session", {"p_date": day.isoformat(), "p_timezone": self.timezone}).execute()
        return _session(res.data[0]) if res.data else None

    def find_members_by_name(self, name: str) -> list[Member]:
        # 뒤 4자리는 서버 내부의 동명이인 확인에만 사용한다.
        res = (
            self.db.table("members")
            .select("id,name,student_id,is_active,phone_last4")
            .eq("name", name)
            .eq("is_active", True)
            .execute()
        )
        return [Member(r["id"], r["name"], r["student_id"], r["is_active"], r.get("phone_last4")) for r in res.data]

    def get_attendance(self, session_id: int, member_id: int) -> Attendance | None:
        # SELECT * FROM attendance WHERE session_id = ? AND member_id = ? LIMIT 1;
        res = (
            self.db.table("attendance")
            .select("*")
            .eq("session_id", session_id)
            .eq("member_id", member_id)
            .limit(1)
            .execute()
        )
        return _attendance(res.data[0]) if res.data else None

    def find_present_by_device(self, session_id: int, device_id: str) -> Attendance | None:
        # 이 휴대폰(device_id)으로 오늘 '출석' 처리된 기록이 있는지
        res = (
            self.db.table("attendance")
            .select("*")
            .eq("session_id", session_id)
            .eq("device_id", device_id)
            .eq("status", "present")
            .limit(1)
            .execute()
        )
        return _attendance(res.data[0]) if res.data else None

    def insert_present(self, session_id: int, member_id: int, device_id: str, now: datetime) -> Attendance:
        # INSERT INTO attendance (...) VALUES (...);  ← 출석 기록 저장. 여기가 "서버로 데이터 전송"의 끝.
        try:
            res = (
                self.db.table("attendance")
                .insert(
                    {
                        "session_id": session_id,
                        "member_id": member_id,
                        "status": "present",
                        "device_id": device_id,
                        "checked_at": now.isoformat(),
                    }
                )
                .execute()
            )
        except Exception as error:  # postgrest.exceptions.APIError
            self._raise_duplicate(error)
        return _attendance(res.data[0])

    def mark_present(self, attendance_id: int, device_id: str, now: datetime) -> None:
        # 운영진이 미리 '공결' 등으로 넣어 둔 줄이 있으면 새로 넣지 않고 그 줄을 '출석'으로 고친다.
        try:
            response = (
                self.db.table("attendance")
                .update({"status": "present", "device_id": device_id, "checked_at": now.isoformat()})
                .eq("id", attendance_id)
                .neq("status", "present")
                .execute()
            )
            if not response.data:
                raise DuplicateAttendance()
        except Exception as error:
            self._raise_duplicate(error)


def build_repo(settings) -> MemoryRepo | SupabaseRepo:
    """.env의 DATA_BACKEND 값을 보고 어느 저장소를 쓸지 고른다."""
    if settings.data_backend == "supabase":
        return SupabaseRepo(settings.supabase_url, settings.supabase_key, settings.timezone)
    return MemoryRepo(settings.timezone, demo=True)
