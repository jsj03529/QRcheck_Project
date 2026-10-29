"""
[config.py] 설정 읽기

서버가 켜질 때 .env 파일(또는 환경변수)에서 설정값을 읽어 Settings 하나로 묶는다.
비밀값(Supabase 키, QR 비밀값)을 코드에 직접 쓰지 않고 .env에 두는 이유는
GitHub에 코드를 올려도 비밀값은 올라가지 않게 하기 위해서다. (.env는 .gitignore에 들어 있음)

다른 파일에서는 이렇게 쓴다:
    settings = Settings.from_env()
    settings.qr_secret   # QR 비밀값
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

# .env 파일 내용을 환경변수로 불러온다. (.env가 없으면 아무 일도 안 함)
load_dotenv()


def _bool(value: str | None) -> bool:
    """'true', '1', 'yes', 'on' 같은 글자를 True로 바꿔준다."""
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)  # frozen=True: 한 번 만들면 값을 바꿀 수 없음 (실수로 덮어쓰기 방지)
class Settings:
    # 데이터를 어디에 저장할지
    #   "memory"   = 데모 모드. 서버 메모리에 예시 데이터를 넣고 돌린다. 서버를 끄면 사라짐.
    #   "supabase" = 실제 Supabase DB에 저장
    data_backend: str = "memory"

    # Supabase 접속 정보 (Supabase 대시보드 > Project Settings > API에서 복사)
    supabase_url: str = ""
    # service_role 키: 모든 테이블을 읽고 쓸 수 있는 관리자 키. 서버에만 두고 절대 공개하지 않는다.
    supabase_key: str = ""

    # QR 담당과 똑같이 맞춰야 하는 비밀값. QR 3장의 주소(토큰)가 이 값으로 만들어진다.
    qr_secret: str = "change-me"
    # 돌려쓰는 QR 장수 (1번, 2번, 3번)
    qr_slots: int = 3

    # 날짜 계산 기준 시간대. "오늘"이 몇 월 며칠인지는 한국 시간으로 판단한다.
    timezone: str = "Asia/Seoul"

    # True면 동명이인이 아니어도 항상 학번을 받는다. (기본은 같은 이름이 있을 때만)
    require_student_id: bool = False

    # True면 개발용 테스트 QR 화면(/dev/qr)을 연다. 배포할 때는 반드시 False.
    dev_mode: bool = False

    @classmethod
    def from_env(cls) -> "Settings":
        """환경변수에서 값을 읽어 Settings를 만든다. 값이 없으면 위의 기본값을 쓴다."""
        return cls(
            data_backend=os.getenv("DATA_BACKEND", "memory").strip().lower(),
            supabase_url=os.getenv("SUPABASE_URL", "").strip(),
            supabase_key=os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip(),
            qr_secret=os.getenv("QR_SECRET", "change-me").strip(),
            qr_slots=int(os.getenv("QR_SLOTS", "3") or 3),
            timezone=os.getenv("APP_TIMEZONE", "Asia/Seoul").strip(),
            require_student_id=_bool(os.getenv("REQUIRE_STUDENT_ID")),
            dev_mode=_bool(os.getenv("DEV_MODE")),
        )
