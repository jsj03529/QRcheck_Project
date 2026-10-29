"""운영진 인증 도입 전까지 DEV_MODE + 직접 연결한 loopback 요청만 허용한다."""
from datetime import date
from ipaddress import ip_address
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response

from . import service
from .tokens import slot_token

ADMIN_DIR = Path(__file__).resolve().parent.parent / "admin-pages"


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

    def attendance_payload(day):
        session = repo.find_session_for_admin(day)
        members = repo.list_active_members()
        records = {r.member_id: r for r in repo.list_attendance(session.id)} if session else {}
        counts = dict(present=0, pending=0, absent=0, excused=0, no_session=0)
        rows = []
        for member in members:
            record = records.get(member.id)
            status = record.status if record else ("pending" if session else "no_session")
            counts[status] += 1
            checked = record.checked_at.astimezone(ZoneInfo(settings.timezone)) if record and record.checked_at else None
            rows.append({"id": member.id, "name": member.name, "studentId": member.student_id,
                         "date": day.isoformat() if session else None, "checkedAt": checked.isoformat() if checked else None,
                         "time": checked.strftime("%H:%M:%S") if checked else None, "status": status})
        return {"date": day.isoformat(), "session": {"id": session.id, "title": session.title, "qrSlot": session.qr_slot} if session else None,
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
        if not 1 <= session.qr_slot <= settings.qr_slots:
            raise HTTPException(409, "활동일의 QR 번호 설정을 확인해주세요.")
        url = str(request.base_url).rstrip("/") + "/c?t=" + slot_token(settings.qr_secret, session.qr_slot)
        return {"date": day.isoformat(), "session": {"qrSlot": session.qr_slot, "title": session.title},
                "url": url, "imageUrl": "/api/admin/qr.svg"}

    @router.get("/api/admin/qr")
    def qr(request: Request):
        return qr_data(request)

    @router.get("/api/admin/qr.svg")
    def image(request: Request):
        data = qr_data(request)
        if not data["url"]:
            raise HTTPException(404, "오늘은 활동일이 아닙니다.")
        image = qrcode.make(data["url"], image_factory=qrcode.image.svg.SvgPathFillImage, border=4)
        return Response(image.to_string(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @router.get("/admin/")
    def home():
        return FileResponse(ADMIN_DIR / "index.html", headers={"Cache-Control": "no-store"})

    @router.get("/admin/{filename:path}")
    def files(filename: str):
        # 소스/문서/로컬 서버 파일을 정적 경로로 노출하지 않는다.
        allowed = {"index.html", "qr.html", "styles.css", "js/admin.js", "js/data.js", "js/auth.js", "js/qr.js"}
        if filename not in allowed:
            raise HTTPException(404)
        return FileResponse(ADMIN_DIR / filename, headers={"Cache-Control": "no-store"})

    return router
