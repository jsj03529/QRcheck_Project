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
    used_codes(활동일)                      그날 이미 나간 난수들
    insert_present(...)                     출석 기록 새로 넣기
    mark_present(...)                       '공결' 등으로 미리 있던 기록을 출석으로 바꾸기
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


# ---------------------------------------------------------------------------
# 저장할 때 생길 수 있는 "중복" 오류
#   DB에 unique 제약을 걸어 둬서, 같은 사람이 같은 날 두 번 저장되거나
#   같은 날 같은 난수가 두 번 나가면 DB가 거절한다. 그걸 이 두 예외로 알려준다.
# ---------------------------------------------------------------------------
class DuplicateAttendance(Exception):
    """같은 활동일에 같은 회원이 이미 기록돼 있음"""


class DuplicateCode(Exception):
    """같은 활동일에 같은 난수가 이미 쓰였음"""


# ---------------------------------------------------------------------------
# 테이블 한 줄을 파이썬 객체로 옮겨 담는 그릇 (sql/schema.sql의 테이블과 1:1)
#   @dataclass를 붙이면 __init__ 같은 걸 자동으로 만들어줘서 짧게 쓸 수 있다.
# ---------------------------------------------------------------------------
@dataclass
class Member:
    """members 테이블 한 줄 = 회원 한 명"""
    id: int
    name: str
    student_id: str                # 학번 (같은 이름이 있을 때 구분용)
    is_active: bool = True         # 탈퇴하면 False


@dataclass
class Session:
    """sessions 테이블 한 줄 = 활동일 하루"""
    id: int
    date: date
    title: str                     # 예: "정기 모임"
    opens_at: datetime             # 출석 받기 시작하는 시각
    closes_at: datetime            # 출석 마감 시각 (지나면 자동 결석 대상)
    qr_slot: int = 1               # 이 활동일에 쓰는 QR 번호 (1, 2, 3)


@dataclass
class Attendance:
    """attendance 테이블 한 줄 = 한 회원의 하루 출석 기록"""
    id: int
    session_id: int                # 어느 활동일인지
    member_id: int                 # 누구인지
    status: str                    # present(출석) / absent(결석) / excused(공결)
    confirm_code: str | None       # 출석할 때 화면에 띄운 4자리 난수
    device_id: str | None          # 출석한 휴대폰 (쿠키에 저장된 기기 번호)
    checked_at: datetime | None    # 출석 시각


# ===========================================================================
# 1) 메모리 저장소 (데모용)
# ===========================================================================
# 데모 모드에서 미리 넣어 두는 회원. 김민수가 두 명이라 동명이인 화면을 시험해볼 수 있다.
DEMO_MEMBERS = [
    ("김준혁", "20231234"),
    ("이서연", "20230001"),
    ("김민수", "20221111"),
    ("김민수", "20242222"),  # 같은 이름 테스트용
    ("박지훈", "20213333"),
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
        if demo:
            self._seed_demo()

    def _seed_demo(self) -> None:
        """데모용 예시 데이터 넣기: 회원 5명 + 지난 4주 활동일 (QR 번호가 1 → 2 → 3 → 1로 돌아가게)"""
        for name, student_id in DEMO_MEMBERS:
            self.add_member(name, student_id)
        today = datetime.now(self.tz).date()
        for weeks_ago in (4, 3, 2, 1):
            day = today - timedelta(weeks=weeks_ago)
            start = datetime.combine(day, time(18, 0), self.tz)  # 그날 18:00 시작
            self.add_session(day, start, start + timedelta(hours=4))  # 22:00 마감
        # 오늘 활동일은 get_session_for_date()가 처음 불릴 때 만들어진다 → 5번째 활동일이라 2번 QR

    # ---------------- 데모·테스트에서 데이터를 넣을 때 쓰는 도우미 ----------------
    def add_member(self, name: str, student_id: str) -> Member:
        member = Member(next(self._ids), name, student_id)
        self.members.append(member)
        return member

    def add_session(
        self, day: date, opens_at: datetime, closes_at: datetime, title: str = "정기 모임", qr_slot: int | None = None
    ) -> Session:
        if qr_slot is None:
            # QR 번호를 안 정해주면 활동일 순서대로 1 → 2 → 3 → 1 ... 로 붙인다.
            qr_slot = len(self.sessions) % 3 + 1
        session = Session(next(self._ids), day, title, opens_at, closes_at, qr_slot)
        self.sessions[day] = session
        return session

    # ---------------- 출석 페이지에서 쓰는 메서드 ----------------
    def get_session_for_date(self, day: date) -> Session | None:
        session = self.sessions.get(day)
        if session is None and self.demo:
            # 데모 모드에서는 오늘 활동일이 없으면 "오늘 하루 종일 출석 가능"한 활동일을 자동으로 만든다.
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

    def list_attendance(self, session_id: int) -> list[Attendance]:
        return [a for a in self.attendance if a.session_id == session_id]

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

    def used_codes(self, session_id: int) -> set[str]:
        return {a.confirm_code for a in self.attendance if a.session_id == session_id and a.confirm_code}

    def insert_present(self, session_id: int, member_id: int, code: str, device_id: str, now: datetime) -> Attendance:
        # 실제 DB의 unique 제약과 똑같이 동작하도록 중복을 직접 검사한다.
        if self.get_attendance(session_id, member_id):
            raise DuplicateAttendance()
        if code in self.used_codes(session_id):
            raise DuplicateCode()
        row = Attendance(next(self._ids), session_id, member_id, "present", code, device_id, now)
        self.attendance.append(row)
        return row

    def mark_present(self, attendance_id: int, code: str, device_id: str, now: datetime) -> None:
        row = next(a for a in self.attendance if a.id == attendance_id)
        if code in self.used_codes(row.session_id):
            raise DuplicateCode()
        row.status, row.confirm_code, row.device_id, row.checked_at = "present", code, device_id, now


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

    def __init__(self, url: str, service_role_key: str):
        if not url or not service_role_key:
            raise RuntimeError("SUPABASE_URL과 SUPABASE_SERVICE_ROLE_KEY를 .env에 넣어주세요.")
        from supabase import create_client  # 데모 모드에서는 필요 없어서 여기서 불러온다

        self.db = create_client(url, service_role_key)

    def find_session_for_admin(self, day: date) -> Session | None:
        return self.get_session_for_date(day)

    def _all_rows(self, table: str, fields: str, column: str, value) -> list[dict]:
        rows = []
        while True:
            page = self.db.table(table).select(fields).eq(column, value).order("id").range(len(rows), len(rows) + 499).execute().data
            rows.extend(page)
            if not page:
                return rows

    def list_active_members(self) -> list[Member]:
        return [Member(r["id"], r["name"], r["student_id"], r["is_active"])
                for r in self._all_rows("members", "id,name,student_id,is_active", "is_active", True)]

    def list_attendance(self, session_id: int) -> list[Attendance]:
        return [_attendance(r) for r in self._all_rows("attendance", "id,session_id,member_id,status,checked_at", "session_id", session_id)]

    @staticmethod
    def _raise_duplicate(error: Exception) -> None:
        """
        Supabase가 '중복이라 저장 못 함' 오류(Postgres 오류 코드 23505)를 주면
        어느 제약에 걸렸는지 보고 DuplicateCode / DuplicateAttendance 로 바꿔서 던진다.
        그 밖의 오류는 그대로 다시 던진다.
        """
        text = f"{error} {getattr(error, 'message', '')} {getattr(error, 'details', '')}"
        if getattr(error, "code", None) == "23505" or "duplicate key" in text:
            if "attendance_code_unique" in text:      # 같은 날 같은 난수
                raise DuplicateCode() from error
            raise DuplicateAttendance() from error    # 같은 날 같은 회원
        raise error

    # ---------------- 출석 페이지에서 쓰는 메서드 ----------------
    def get_session_for_date(self, day: date) -> Session | None:
        # SELECT * FROM sessions WHERE date = '오늘' LIMIT 1;
        res = self.db.table("sessions").select("*").eq("date", day.isoformat()).limit(1).execute()
        return _session(res.data[0]) if res.data else None

    def find_members_by_name(self, name: str) -> list[Member]:
        # SELECT id, name, student_id, is_active FROM members WHERE name = '이름' AND is_active = true;
        res = (
            self.db.table("members")
            .select("id,name,student_id,is_active")
            .eq("name", name)
            .eq("is_active", True)
            .execute()
        )
        return [Member(r["id"], r["name"], r["student_id"], r["is_active"]) for r in res.data]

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

    def used_codes(self, session_id: int) -> set[str]:
        # SELECT confirm_code FROM attendance WHERE session_id = ? AND confirm_code IS NOT NULL;
        res = (
            self.db.table("attendance")
            .select("confirm_code")
            .eq("session_id", session_id)
            .not_.is_("confirm_code", "null")
            .execute()
        )
        return {r["confirm_code"] for r in res.data}

    def insert_present(self, session_id: int, member_id: int, code: str, device_id: str, now: datetime) -> Attendance:
        # INSERT INTO attendance (...) VALUES (...);  ← 출석 기록 저장. 여기가 "서버로 데이터 전송"의 끝.
        try:
            res = (
                self.db.table("attendance")
                .insert(
                    {
                        "session_id": session_id,
                        "member_id": member_id,
                        "status": "present",
                        "confirm_code": code,
                        "device_id": device_id,
                        "checked_at": now.isoformat(),
                    }
                )
                .execute()
            )
        except Exception as error:  # postgrest.exceptions.APIError
            self._raise_duplicate(error)
        return _attendance(res.data[0])

    def mark_present(self, attendance_id: int, code: str, device_id: str, now: datetime) -> None:
        # 운영진이 미리 '공결' 등으로 넣어 둔 줄이 있으면 새로 넣지 않고 그 줄을 '출석'으로 고친다.
        try:
            (
                self.db.table("attendance")
                .update({"status": "present", "confirm_code": code, "device_id": device_id, "checked_at": now.isoformat()})
                .eq("id", attendance_id)
                .execute()
            )
        except Exception as error:
            self._raise_duplicate(error)


def build_repo(settings) -> MemoryRepo | SupabaseRepo:
    """.env의 DATA_BACKEND 값을 보고 어느 저장소를 쓸지 고른다."""
    if settings.data_backend == "supabase":
        return SupabaseRepo(settings.supabase_url, settings.supabase_key)
    return MemoryRepo(settings.timezone, demo=True)
