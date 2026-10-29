"""
[main.py] 웹 서버 (주소와 화면을 연결하는 곳)

FastAPI로 만든 웹 서버다. "이 주소로 들어오면 이 함수를 실행해라"를 정해 둔다.
실제 출석 판단은 service.py에 맡기고, 여기서는 요청을 받고 화면(HTML)이나 JSON을 돌려주기만 한다.

[주소 목록]
    GET  /              QR 없이 들어왔을 때 안내 문구
    GET  /c?t=토큰      QR을 찍으면 열리는 출석 페이지 (이름 입력 + 출석하기 버튼)
    POST /api/checkin   출석하기 버튼을 누르면 휴대폰이 이름(+학번)을 여기로 보냄 → 난수를 돌려줌
    GET  /dev/qr        개발용 테스트 QR 3장 (DEV_MODE=true일 때만)

[실행]
    uvicorn app.main:app --reload
    → 맨 아래 app = create_app() 이 실행되면서 서버가 만들어진다.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from urllib.parse import urlparse

import qrcode
import qrcode.image.svg
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from . import service
from .config import Settings
from .repo import build_repo
from .tokens import slot_token
from .admin import create_admin_router

BASE_DIR = Path(__file__).parent
DEVICE_COOKIE = "did"            # 휴대폰마다 붙이는 기기 번호를 저장하는 쿠키 이름
ONE_YEAR = 60 * 60 * 24 * 365    # 쿠키 유효 기간 (초)


class CheckinIn(BaseModel):
    """출석하기 버튼을 눌렀을 때 휴대폰이 보내는 JSON의 모양 (pydantic이 자동으로 검사해줌)"""
    token: str = ""             # QR 주소에 있던 토큰
    name: str = ""                   # 입력한 이름
    student_id: str | None = None    # 같은 이름이 있을 때 입력한 학번


def qr_svg(text: str) -> str:
    """주소를 QR 코드 그림(SVG)으로 만든다. 개발용 /dev/qr 화면에서만 쓴다."""
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, border=0)
    svg = img.to_string(encoding="unicode")
    # QR 라이브러리가 mm 단위 고정 크기를 넣어서, 그걸 지우고 CSS로 크기를 맞춘다.
    return svg.replace('width="', 'data-w="', 1).replace('height="', 'data-h="', 1)


def create_app(settings: Settings | None = None, repo=None) -> FastAPI:
    """
    웹 서버를 만든다.
    settings, repo를 밖에서 넣을 수 있게 한 이유: 테스트할 때 가짜 설정·데모 저장소를 넣으려고.
    아무것도 안 넣으면 .env를 읽어서 만든다.
    """
    settings = settings or Settings.from_env()
    repo = repo or build_repo(settings)

    app = FastAPI(title="QR 출석체크 회원 화면", docs_url="/docs" if settings.dev_mode else None, redoc_url=None)
    app.include_router(create_admin_router(settings, repo))
    # /static/... 주소로 CSS, JS 파일을 그대로 내보낸다
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    # Jinja2: HTML 파일 안의 {{ 변수 }} 자리에 값을 채워 넣어 주는 템플릿 엔진
    templates = Jinja2Templates(directory=BASE_DIR / "templates")

    # ------------------------------------------------------------------ 공통 도우미
    def message_page(request: Request, title: str, body: str, status: int = 200):
        """제목 + 안내 문장 한 줄짜리 화면 (출석할 수 없어요, 첫 화면 등)"""
        return templates.TemplateResponse(request, "message.html", {"title": title, "body": body}, status_code=status)

    def ensure_device_cookie(request: Request, response, device_id: str | None = None):
        """
        이 휴대폰에 기기 번호 쿠키가 없으면 새로 하나 붙여 준다.
        로그인이 없어서 "같은 휴대폰인지"를 이 쿠키로 구분한다 (휴대폰 1대당 하루 1명 출석).
        httponly: 자바스크립트가 쿠키를 못 읽고 못 바꾸게 막음
        """
        if not request.cookies.get(DEVICE_COOKIE):
            response.set_cookie(
                DEVICE_COOKIE, device_id or uuid.uuid4().hex, httponly=True, samesite="lax", max_age=ONE_YEAR
            )
        return response

    # ------------------------------------------------------------------ 첫 화면
    @app.get("/", response_class=HTMLResponse)
    def home(request: Request):
        return message_page(request, "QR 출석체크", "동아리실에 있는 QR을 휴대폰 카메라로 찍어 주세요.")

    # ------------------------------------------------------------------ 1. 출석 페이지
    @app.get("/c", response_class=HTMLResponse)
    def checkin_page(request: Request, t: str = ""):
        """
        QR을 찍으면 열리는 주소. 주소 끝의 ?t=토큰 이 t 로 들어온다.
        활동일·시간·QR 번호가 맞으면 출석 화면을, 아니면 '출석할 수 없어요' 화면을 보여준다.
        """
        now = service.utcnow()
        problem, session = service.check_entry(repo, settings, t, now)
        if problem:
            body = problem.to_json()["message"]
            if problem.status == "not_open":
                body += f" 출석 시간은 {problem.extra['hours']}이에요."
            resp = message_page(request, "출석할 수 없어요", body, 400)
        else:
            # checkin.html 안의 {{ token }}, {{ date }} 같은 자리에 이 값들이 채워진다
            resp = templates.TemplateResponse(
                request,
                "checkin.html",
                {
                    "token": t,  # 화면에 숨겨 두었다가 출석하기 버튼을 누를 때 다시 보냄
                    "date": service.date_label(session.date),
                    "title": session.title,
                    "require_student_id": settings.require_student_id,
                },
            )
        return ensure_device_cookie(request, resp)

    @app.post("/api/checkin")
    def checkin_api(body: CheckinIn, request: Request):
        """
        출석하기 버튼을 누르면 checkin.js가 이 주소로 {token, name, student_id}를 보낸다.
        service.check_in()이 판단·저장하고, 결과를 JSON으로 돌려준다.
            성공:       {"status": "ok", "code": "4821", "name": "김준혁", ...}
            같은 이름:  {"status": "need_student_id", "message": "같은 이름이 있어요. 학번을 입력해 주세요."}
        """
        device_id = request.cookies.get(DEVICE_COOKIE) or uuid.uuid4().hex
        result = service.check_in(
            repo, settings, token=body.token, name=body.name, student_id=body.student_id, device_id=device_id
        )
        return ensure_device_cookie(request, JSONResponse(result.to_json()), device_id)

    # ------------------------------------------------------------------ 개발용 테스트 QR
    # 친구가 만든 QR이 없어도 휴대폰으로 찍어서 시험해볼 수 있게 QR 3장을 보여준다.
    # DEV_MODE=true일 때만 이 주소가 생긴다. (배포할 땐 꺼서 아무나 QR을 못 보게)
    if settings.dev_mode:

        @app.get("/dev/qr", response_class=HTMLResponse)
        def dev_qr(request: Request):
            now = service.utcnow()
            day = service.local_today(settings, now)
            session = repo.get_session_for_date(day)
            base = str(request.base_url).rstrip("/")   # 지금 이 화면을 연 주소 (예: http://192.168.0.10:8000)
            qrs = []
            for slot in range(1, settings.qr_slots + 1):
                url = f"{base}/c?t={slot_token(settings.qr_secret, slot)}"
                qrs.append({"slot": slot, "url": url, "svg": qr_svg(url), "today": bool(session and slot == session.qr_slot)})
            qrs.sort(key=lambda q: not q["today"])  # 오늘 쓰는 QR을 맨 위로
            host = urlparse(base).hostname or ""
            return templates.TemplateResponse(
                request,
                "dev_qr.html",
                {
                    "qrs": qrs,
                    "date": service.date_label(day),
                    "session": session,
                    # localhost로 열면 QR 안 주소도 localhost라 휴대폰에서 안 열린다는 경고용
                    "localhost": host in {"localhost", "127.0.0.1", "0.0.0.0"},
                    "demo": settings.data_backend == "memory",
                },
            )

    return app


# uvicorn이 이 app 을 찾아서 서버를 띄운다 (uvicorn app.main:app)
app = create_app()
