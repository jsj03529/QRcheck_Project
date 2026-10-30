"""프로젝트 루트 .env 및 환경변수에서 서버 설정을 읽는다."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_PATH)


def _bool(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # 직접 객체를 주입하는 테스트는 memory. 실제 실행의 기본값은 from_env의 supabase.
    data_backend: str = "memory"
    supabase_url: str = ""
    supabase_key: str = ""
    qr_secret: str = "change-me"
    public_base_url: str = ""
    auto_local_address: bool = False
    timezone: str = "Asia/Seoul"
    require_phone_last4: bool = False
    dev_mode: bool = False

    def __post_init__(self):
        if self.data_backend not in {"memory", "supabase"}:
            raise ValueError("DATA_BACKEND는 memory 또는 supabase여야 합니다.")
        ZoneInfo(self.timezone)
        if self.public_base_url:
            url = urlparse(self.public_base_url)
            if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                    or url.password or url.query or url.fragment or url.hostname == "0.0.0.0"):
                raise ValueError("PUBLIC_BASE_URL에는 http(s) 접속 주소를 입력하세요. 0.0.0.0은 접속 주소가 아닙니다.")
        if self.data_backend == "supabase":
            if not self.supabase_url or not self.supabase_key:
                raise ValueError(".env의 SUPABASE_URL과 SUPABASE_SECRET_KEY(또는 SUPABASE_SERVICE_ROLE_KEY)를 설정해 주세요.")
            if len(self.qr_secret) < 32 or self.qr_secret == "change-me":
                raise ValueError("Supabase 모드의 QR_SECRET은 임의의 32글자 이상으로 설정해 주세요.")

    @classmethod
    def from_env(cls) -> "Settings":
        on_vercel = _bool(os.getenv("VERCEL"))
        backend = os.getenv("DATA_BACKEND", "supabase").strip().lower()
        if on_vercel and backend != "supabase":
            raise ValueError("Vercel 배포는 DATA_BACKEND=supabase로 실행해야 합니다.")
        return cls(
            data_backend=backend,
            supabase_url=os.getenv("SUPABASE_URL", "").strip(),
            supabase_key=(os.getenv("SUPABASE_SECRET_KEY", "") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")).strip(),
            qr_secret=os.getenv("QR_SECRET", "change-me").strip(),
            public_base_url=os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/"),
            auto_local_address=_bool(os.getenv("AUTO_LOCAL_ADDRESS")) and not on_vercel,
            timezone=os.getenv("APP_TIMEZONE", "Asia/Seoul").strip(),
            require_phone_last4=_bool(os.getenv("REQUIRE_PHONE_LAST4")),
            dev_mode=_bool(os.getenv("DEV_MODE")) and not on_vercel,
        )
