"""운영진 인증 도입 전까지 DEV_MODE + 직접 연결한 loopback 요청만 허용한다."""
from datetime import date, datetime, time
from ipaddress import ip_address
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from . import service
from .qr import checkin_url, is_loopback_url, LocalAddressUnavailable
from .repo import SessionConflict

ADMIN_DIR = Path(__file__).resolve().parent.parent / "admin-pages"


class SessionTimeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_date: date = Field(alias="date")
    opens: time
    closes: time
    session_id: int | None = Field(default=None, gt=0)


def create_admin_router(settings, repo):
    def local_dev_only(request: Request):
        try:
            local = ip_address(request.client.host).is_loopback
        except (ValueError, AttributeError):
            local = False
        # Forwarded/Host 헤더를 근거로 외부 요청을 로컬로 신뢰하지 않는다.
        host = request.url.hostname
        if (not settings.dev_mode or not local or host not in {"localhost", "127.0.0.1", "::1"}
                or any(h in request.headers for h in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto"))):
            raise HTTPException(403, "관리자 기능은 로컬 개발 모드에서만 사용할 수 있습니다.")

    router = APIRouter(dependencies=[Depends(local_dev_only)])

    def session_time_payload(day, session):
        tz = ZoneInfo(settings.timezone)
        now = service.utcnow().astimezone(tz)
        return {"date": day.isoformat(), "today": now.date().isoformat(), "now": now.isoformat(),
                "timezone": settings.timezone, "persistent": settings.data_backend == "supabase",
                "session": {"id": session.id, "title": session.title,
                            "opens": session.opens_at.astimezone(tz).strftime("%H:%M:%S"),
                            "closes": session.closes_at.astimezone(tz).strftime("%H:%M:%S")}
                if session else None}

    @router.get("/api/admin/session-time")
    def session_time(date: date | None = None):
        day = date or service.local_today(settings, service.utcnow())
        return session_time_payload(day, repo.find_session_for_admin(day))

    @router.put("/api/admin/session-time")
    def save_session_time(body: SessionTimeIn, request: Request):
        origin = request.headers.get("origin")
        if ((origin is not None and origin != str(request.base_url).rstrip("/"))
                or request.headers.get("sec-fetch-site") == "cross-site"):
            raise HTTPException(403, "관리자 화면을 연 주소에서만 시간을 저장할 수 있습니다.")
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "JSON 형식으로 시간을 전송해 주세요.")
        if body.session_date < service.local_today(settings, service.utcnow()):
            raise HTTPException(422, "오늘 또는 이후 날짜만 설정할 수 있습니다.")
        if body.opens.tzinfo or body.closes.tzinfo or body.opens >= body.closes:
            raise HTTPException(422, "시작·마감은 같은 날의 한국 시간으로 입력하고, 마감을 시작보다 늦게 설정해 주세요.")
        tz = ZoneInfo(settings.timezone)
        try:
            session = repo.save_session_time(body.session_date,
                                            datetime.combine(body.session_date, body.opens, tz),
                                            datetime.combine(body.session_date, body.closes, tz), body.session_id)
        except SessionConflict as error:
            raise HTTPException(409, "활동일이 변경되었습니다. 시간을 다시 불러온 뒤 저장해 주세요.") from error
        return session_time_payload(body.session_date, session)

    def attendance_payload(day):
        now = service.utcnow()
        session = repo.find_session_for_admin(day)
        repo.finalize_attendance(now)
        members = repo.list_active_members()
        if session:
            members = [m for m in members if m.created_at is None or m.created_at <= session.closes_at]
        records = {r.member_id: r for r in repo.list_attendance(session.id)} if session else {}
        cumulative = repo.member_stats(day, now)
        counts = dict(present=0, pending=0, absent=0, no_session=0)
        rows = []
        for member in members:
            record = records.get(member.id)
            status = ("no_session" if not session else "present" if record and record.status == "present"
                      else "absent" if now > session.closes_at else "pending")
            counts[status] += 1
            checked = record.checked_at.astimezone(ZoneInfo(settings.timezone)) if status == "present" and record.checked_at else None
            stats = cumulative.get(member.id, {"present": 0, "total": 0})
            rate = round(stats["present"] / stats["total"] * 100, 1) if stats["total"] else None
            rows.append({"id": member.id, "name": member.name, "studentId": member.student_id,
                         "date": day.isoformat() if session else None, "checkedAt": checked.isoformat() if checked else None,
                         "time": checked.strftime("%H:%M:%S") if checked else None, "status": status,
                         "cumulative": {**stats, "rate": rate}})
        return {"date": day.isoformat(), "session": {"id": session.id, "title": session.title,
                "hours": service.hours_label(session, settings), "closed": now > session.closes_at} if session else None,
                "rate": round(counts["present"] / len(members) * 100, 1) if session and members else None,
                "rows": rows, "counts": {"total": len(members), **counts}}

    @router.get("/api/admin/attendance")
    def attendance(date: date):
        return attendance_payload(date)

    @router.get("/api/admin/summary")
    def summary():
        return attendance_payload(service.local_today(settings, service.utcnow()))

    def qr_data(request):
        day = service.local_today(settings, service.utcnow())
        session = repo.find_session_for_admin(day)
        if not session:
            return {"date": day.isoformat(), "session": None, "url": None, "imageUrl": None}
        try:
            url = checkin_url(settings, session, str(request.base_url))
        except LocalAddressUnavailable as error:
            raise HTTPException(503, str(error)) from error
        now = service.utcnow()
        phase = "upcoming" if now < session.opens_at else "closed" if now > session.closes_at else "open"
        return {"date": day.isoformat(),
                "session": {"id": session.id, "title": session.title, "hours": service.hours_label(session, settings)},
                "url": url, "imageUrl": "/api/admin/qr.svg", "phase": phase,
                "mobileReachable": not is_loopback_url(url)}

    @router.get("/api/admin/qr")
    def qr(request: Request):
        return qr_data(request)

    @router.get("/api/admin/qr.svg")
    def image(request: Request, day: date | None = None, session_id: int | None = None):
        data = qr_data(request)
        if not data["url"]:
            raise HTTPException(404, "오늘은 활동일이 아닙니다.")
        if (day and day.isoformat() != data["date"]) or (session_id and session_id != data["session"]["id"]):
            raise HTTPException(409, "활동일이 바뀌었습니다. 오늘의 QR을 다시 불러오세요.")
        image = qrcode.make(data["url"], image_factory=qrcode.image.svg.SvgPathFillImage, border=4)
        return Response(image.to_string(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @router.get("/admin/")
    def home():
        return FileResponse(ADMIN_DIR / "index.html", headers={"Cache-Control": "no-store"})

    if settings.dev_mode:
        @router.get("/dev/qr")
        def dev_qr():
            return RedirectResponse("/admin/qr.html")

    @router.get("/admin/{filename:path}")
    def files(filename: str):
        # 소스/문서/로컬 서버 파일을 정적 경로로 노출하지 않는다.
        allowed = {"index.html", "qr.html", "styles.css", "js/admin.js", "js/data.js", "js/auth.js", "js/qr.js", "js/session-time.js"}
        if filename not in allowed:
            raise HTTPException(404)
        return FileResponse(ADMIN_DIR / filename, headers={"Cache-Control": "no-store"})

    return router
