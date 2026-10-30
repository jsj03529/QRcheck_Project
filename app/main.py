"""회원 출석 화면과 API. QR/관리자 화면은 localhost에서만 연다."""
from __future__ import annotations

import uuid
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field

from . import service
from .admin import create_admin_router
from .config import Settings
from .console import configure_console_links
from .repo import build_repo

BASE_DIR = Path(__file__).parent
DEVICE_COOKIE = "did"
ONE_YEAR = 60 * 60 * 24 * 365


class CheckinIn(BaseModel):
    token: str = Field(default="", max_length=150)
    name: str = Field(default="", max_length=100)
    phone_last4: str | None = Field(default=None, max_length=40)


def create_app(settings: Settings | None = None, repo=None) -> FastAPI:
    settings = settings or Settings.from_env()
    configure_console_links(settings)
    repo = repo if repo is not None else build_repo(settings)
    app = FastAPI(title="QR 출석체크", docs_url="/docs" if settings.dev_mode else None, redoc_url=None)
    app.state.repo = repo
    app.state.settings = settings
    app.include_router(create_admin_router(settings, repo))
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=BASE_DIR / "templates")

    @app.middleware("http")
    async def private_responses(request, call_next):
        response = await call_next(request)
        if request.url.path.startswith(("/c", "/api/", "/admin/", "/dev/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(APIError)
    @app.exception_handler(httpx.RequestError)
    async def database_unavailable(request, error):
        return JSONResponse({"status": "unavailable", "message": "데이터베이스에 연결하지 못했어요. 잠시 후 다시 시도해 주세요."}, status_code=503)

    def message_page(request, title, body, status=200):
        return templates.TemplateResponse(request, "message.html", {"title": title, "body": body}, status_code=status)

    def ensure_device_cookie(request, response, device_id=None):
        if not request.cookies.get(DEVICE_COOKIE):
            response.set_cookie(DEVICE_COOKIE, device_id or uuid.uuid4().hex, httponly=True,
                                secure=request.url.scheme == "https", samesite="lax", max_age=ONE_YEAR)
        return response

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return message_page(request, "QR 출석체크", "화면에 표시된 오늘의 QR을 휴대폰 카메라로 찍어 주세요.")

    @app.get("/c", response_class=HTMLResponse)
    def checkin_page(request: Request, t: str = ""):
        problem, session = service.check_entry(repo, settings, t, service.utcnow())
        if problem:
            body = problem.to_json()["message"]
            if problem.status == "not_open":
                body += f" 출석 시간은 {problem.extra['hours']}이에요."
            response = message_page(request, "출석할 수 없어요", body, 400)
        else:
            response = templates.TemplateResponse(request, "checkin.html", {
                "token": t, "date": service.date_label(session.date), "title": session.title,
                "require_phone_last4": settings.require_phone_last4,
            })
        return ensure_device_cookie(request, response)

    @app.post("/api/checkin")
    def checkin_api(body: CheckinIn, request: Request):
        device_id = request.cookies.get(DEVICE_COOKIE) or uuid.uuid4().hex
        result = service.check_in(repo, settings, token=body.token, name=body.name,
                                  phone_last4=body.phone_last4, device_id=device_id)
        return ensure_device_cookie(request, JSONResponse(result.to_json()), device_id)

    return app


app = create_app()
